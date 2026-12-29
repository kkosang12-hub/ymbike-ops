/**
 * ============================================================
 *  유명바이크 업무관리 DB · 시트 연동 (Apps Script)
 *  YMBike OPS 앱 ↔ 구글 시트 2-way
 * ============================================================
 *  연결 시트 (v21 부터)
 *    · '유명바이크 2026 업무일지_V3.0_이전백업'
 *      https://docs.google.com/spreadsheets/d/1hCmwv6QSTEP6OQeyYXBnT0encOOr36WBHTpW4Ywy15w/edit
 *    · 아래 BOOK_ID 하나만 바꾸면 다른 시트로도 옮길 수 있다.
 *    · v21: v20 까지 쓰던 '유명바이크 업무관리 DB 시험판' 시트에서 이 시트로 교체했다.
 *          헤더·탭 구성은 같고, 이 시트에는 '타임스탬프' 열과 '재고이력' 탭이 아직 없다
 *          (타임스탬프는 없으면 건너뛰고, 재고이력은 첫 재고 조정 때 자동 생성).
 *          캐시 키 버전을 ymops14 → ymops15 로 올려 이전 시트의 캐시가 섞이지 않게 했다.
 *
 *  시트 탭 ↔ 앱 화면 (v6 매핑)
 *    정비  repair     ← '정비진행관리'      (완료 일시, 수입사(브랜드), 견적 / 처리결과, 성명 …)
 *    판매  sales      ← '자전거판매 현황표'  (내   용, 모델명 (사이즈,규격), 진행 메모, 성명 …)
 *    재고  inventory  ← '재고관리표 ver2'    (모델, MY, 1층재고·복층재고·2층조립·4층박스 …)
 *    업무  tasks      ← '업무리포트'         (진행 업무, 시작(예정일), 마감(예정일), 비고(근무자 코맨트) …)
 *    동의  consent    ← '정비동의서'         (타임스탬프, 고객확인란 · 성명, 연락처, 연령대, 비고 … · 읽기 전용, v30 부터 delete 만 허용)
 *    출퇴근 attendance → v17 부터 시트 연동 해제. 앱 기기(localStorage)에만 저장하고
 *                         '출퇴근 관리'·'출퇴근기록' 탭은 읽지도 쓰지도 않는다(탭은 그대로 둠).
 *    · 시트 헤더는 띄어쓰기·줄바꿈을 무시하고 찾는다. 열 순서가 바뀌어도, 중간에 열이 끼어도 된다.
 *    · 앱이 쓰는 열 이름(모델명·고객명·1층 …)은 그대로 두고, 시트 쪽 이름만 아래 TYPES 에서 맞춘다.
 *
 *  읽기  : GET  .../exec?token=...&action=all              (예전 형식 · 행마다 열 이름)
 *          GET  .../exec?token=...&action=all&compact=1    (압축 형식 · {cols, rows}, 각 행 끝에 _row = 시트 1-based 행 번호)
 *          GET  .../exec?token=...&action=recent&compact=1 (최근 정비 80 + 최근 판매 50 + 업무 전체 + 최근 동의서 30 — 빠른 반영용)
 *          GET  .../exec?token=...&action=boot&compact=1   (앱 시작용 · 최근 정비 50 + 최근 판매 30 + 최근 업무 30 + 최근 동의서 25, 재고·출퇴근 없음 · 30~35KB)
 *          GET  .../exec?token=...&action=tab&tab=inventory&compact=1 (탭 하나만 — 뒤에서 재고만 갱신할 때)
 *          GET  .../exec?token=...&action=tab&tab=consent&compact=1  (정비동의서 전체 — 필요할 때만 불러온다)
 *          (v17: action=attendance · tab=attendance 는 시트를 읽지 않고 local_only 안내만 돌려준다)
 *          fresh=1 을 붙이면 캐시를 건너뛰고 시트에서 새로 읽는다.
 *  쓰기  : POST .../exec?token=...   {action:"add", type:"repair"|"sale"|"task", record:{...}, token:"..."}
 *          POST .../exec?token=...   {action:"update", type:"repair"|"sale"|"task", row:<시트 행>,
 *                                     data:{...바꿀 열만...}, expect:{고객명:"...",모델명:"..."}, token:"..."}
 *          POST .../exec?token=...   {action:"delete", type:"repair"|"sale", row:<시트 행>, expect:{고객명:"...",모델명:"..."}, token:"..."}
 *          POST .../exec?token=...   {action:"delete", type:"consent", row:<시트 행>, expect:{고객명:"<성명>", 전화번호:"<연락처>"}, token:"..."}
 *          POST .../exec?token=...   {action:"stock", model:"...", color:"...", size:"...",
 *                                     locations:{"1층":3,"복층":0,"2층조립":1,"4층박스":0}, token:"..."}
 *          (v17: POST action:"attendance" 는 시트를 쓰지 않고 {ok:false, error:"local_only"} 를 돌려준다)
 *
 *  토큰이 없거나 틀리면 시트를 읽기 전에 {ok:false, error:"unauthorized"} 만 돌려준다.
 *
 *  속도 (v5 → v7)
 *   · getDisplayValues() 로 읽어 셀마다 Date → 문자열 변환(Utilities.formatDate)을 하지 않는다.
 *   · compact=1 이면 열 이름을 행마다 되풀이하지 않는다(응답 크기 1/4 수준).
 *   · v7: CacheService 100KB/키 상한을 넘던 전체 응답(약 380KB)을 조각(chunk)으로 나눠 캐시한다.
 *         (gzip → base64 로 줄여 90,000자 이하 조각으로 저장, 조각 수는 meta 키에 기록)
 *         doPost·onEdit 때 모든 조각 키를 지운다. CACHE_SEC = 180초.
 *   · v7: 표의 실제 마지막 행(findTableLastRow)만 읽어 아래쪽 빈 서식/수식 줄을 스캔하지 않는다.
 *   · v7: action=recent 는 마지막 N행만 읽어 빠르게 돌려준다(캐시도 같은 방식으로 조각 저장).
 *   · v18: 정비 접수 저장(doPost add repair) 때 '정비진행관리'의 '타임스탬프' 열에
 *          현재 시각(Asia/Seoul)을 자동 기록한다. 읽을 때도 날짜만으로 자르지 않고 시각까지 둔다.
 *    · v19: 재고 조정 이력('재고이력' 탭 — action:"stock" 본문의 logs 를 append, action=tab&tab=stock_log 로 최근 300줄만 읽기).
 *          boot / recent / all 에는 넣지 않는다(앱 시작 속도 유지).
 *    · v20: 시트를 오름차순(옛날 → 최신)으로 쓴다. doPost add(정비·판매)는 표의 마지막 기록 줄 바로 아래에
 *          붙이고(insertRowAfter(1) 없음) 바로 위 기록 줄의 서식을 복사한다. boot/recent 는
 *          readTailCompact/sliceTail 로 맨 아래(최신) 50·30행만 읽어 시작 속도를 지킨다.
 *    · v21: 연결 시트를 '유명바이크 2026 업무일지_V3.0_이전백업'으로 교체(BOOK_ID 변경),
 *          CACHE_VER ymops14 → ymops15 (이전 시트 캐시 충돌 방지). 로직은 v20 그대로다.
 *    · v22: action:"delete" — 정비·판매 기록을 '취소' 대신 시트에서 실제로 지운다.
 *          update 와 같은 안전 확인(expect: 고객명·모델명)이 맞을 때만 sh.deleteRow(row) 하고,
 *          확인이 하나도 없거나 값이 다르면 row_mismatch 로 거부한다. 지운 뒤 조각 캐시를 비운다.
 *    · v23: 재고이력에 색상·사이즈 열 추가(J·K, 예전 9열 머리글에는 자동으로 머리글만 덧붙임).
 *          같은 모델명의 다른 색상·사이즈 이력을 구분해 보여 주기 위해서다.
 *          appendStockLog 는 같은 건(일시·모델·색상·사이즈·위치·전후·차이)이 이미 있으면 또 적지 않는다(재전송 중복 방지).
 *          CACHE_VER ymops15 → ymops16 (열 구성 변경).
 *    · v24: 재고 조정(action:"stock") 정확한 행에만 쓰기 + 충돌 방지.
 *          - 앱이 보내는 row(시트 행 번호)를 확인하고, 그 행이 정말 같은 상품(모델·색상·사이즈)일 때만 고친다.
 *            예전처럼 모델·색상·사이즈 이름으로만 찾으면 같은 이름의 행이 여러 개일 때 전부 덮어쓰게 된다.
 *          - 앱이 보내는 base(앱이 보고 있던 층별 수량)가 시트 현재 값과 다르면 쓰지 않고
 *            { ok:true, updated:0, error:"stock_conflict", current:{층별 현재 수량} } 를 돌려준다.
 *            (시트에서 직접 고쳤거나 다른 기기가 먼저 바꾼 경우 — 낡은 앱 값으로 시트를 덮어쓰지 않는다)
 *          - locations 에 들어 있는 층만 쓴다(빈 칸을 0으로 채우지 않는다).
 *          - appendStockLog 는 이번 요청의 logs 가 이미 시트에 있는 건까지 '반영됨(logged)' 으로 센다
 *            (재전송 때 일부만 새로 적혀도 앱의 '시트 대기' 표시가 풀리도록).
 *    · v25: 상품 추가(action:"stock_add") · 상품 정보 수정(action:"stock_edit").
 *          - stock_add: 모델명(필수)·제조사·상품분류·연식(MY)·색상·사이즈·소비자가·층별 초기 재고
 *            (1층/복층/2층조립/4층박스)·상세사양(프레임·변속·브레이크·무게·권장키·비고)을 받아
 *            '재고관리표 ver2' 표의 실제 마지막 기록 줄 바로 아래에 새 상품 줄을 만든다.
 *            그 줄에 원래 있던 값(체크박스 위치확인·가격표 등)과 수식은 그대로 두고,
 *            바꿔야 할 칸만 덮어쓴다(서식은 바로 위 기록 줄을 복사). 새 시트 행 번호(row)와 쓴 값(record)을 돌려준다.
 *            초기 재고가 있는 층은 '재고이력'에도 '상품 추가' 로 한 줄씩 남긴다(logged).
 *          - stock_edit: row(시트 행 번호)의 상품이 앱이 보고 있던 상품(expect: 모델명·색상·사이즈)과
 *            다르면 row_mismatch 로 거부한다. 수량 열과 수식 칸은 건드리지 않고,
 *            지정된 정보 열(상품분류·제조사·연식·모델명·색상·사이즈·소비자가·상세사양·비고)만 바꿔 쓴다
 *            (수량은 action:"stock" 의 일). 값은 그대로/숫자로 정리해 쓰고 바뀐 칸 수(updated)를 돌려준다.
 *          - 둘 다 성공하면 조각 캐시를 비워 다음 boot·inventory 읽기가 바로 새 내용을 받는다.
 *          CACHE_VER ymops16 → ymops17.
 *    · v26: 재고 데이터 확인(드롭다운) 목록을 앱에 내려준다.
 *          재고관리표 ver2 의 카테고리(A열)·제조사(B열)처럼 '목록에서만 고르는' 열에 목록 밖의 값을 쓰면
 *          시트가 데이터 확인 규칙 위반으로 거부한다(그 줄의 앞 몇 칸만 쓰이고 중단됨).
 *          → getStockRules() 가 시트 2행의 DataValidation 에서 VALUE_IN_LIST 목록을 읽어
 *            action=tab&tab=inventory 와 action=all 응답의 rules 로 내려준다(6시간 캐시, onEdit 비움).
 *            앱은 그 목록을 카테고리·제조사 드롭다운으로 보여 주고,
 *            addStock·editStock 도 목록 밖의 값은 { ok:false, error:"invalid_value", field, allowed, message } 로 먼저 막는다.
 *    · v27: 결제수단(현금·카드·계좌이체) 열을 읽고 쓴다.
 *          시트 '정비진행관리' P열 · '자전거판매 현황표' O열(비고 바로 오른쪽, 2026-12-19 머리글 추가)의
 *          '결제수단' 열을 TYPES.repair·sales 에 매핑했다. 지금까지 앱은 결제수단을 보냈지만
 *          서버 매핑에 없어 시트에 저장되지 않았고, 다시 읽어 온 기록에도 결제수단이 없었다.
 *          boot·recent·all·tab 응답의 cols/행에 결제수단이 함께 실린다.
 *          CACHE_VER ymops17 → ymops18 (열 구성 변경).
 *    · v28: 결제수단 전용 열 매핑을 되돌린다 (2026-12-19).
 *          시트 '정비진행관리' P열 · '자전거판매 현황표' O열에 잠시 생겼던 '결제수단' 머리글을 지우고
 *          원래대로 되돌렸으므로 TYPES.repair·sales 에서 결제수단 항목을 뺀다.
 *          이제 앱이 결제수단 + 메모를 '비고' 한 칸에 합쳐 보낸다(예: "카드 · 헬멧 증정").
 *          CACHE_VER ymops18 → ymops19 (열 구성 변경 · 헤더 매핑 캐시 비움).
 *    · v29: 정비동의서 가벼운 확인 경로 (2026-12-19).
 *          GET .../exec?token=...&action=tab&tab=consent&compact=1&fresh=1&limit=20
 *          → CacheService 를 전혀 거치지 않고(mapOf 포함) '정비동의서' 맨 아래 최근 limit행만 읽어 바로 돌려준다.
 *            응답에 meta { fresh, limit, returned, lastRow, lastStamp } 를 붙인다.
 *            (기존 action=tab&tab=consent 는 그대로 — fresh 없으면 조각 캐시, fresh=1 이면 전체 새로 읽기)
 *    · v30: 정비동의서(consent) 실제 삭제 허용 (2026-12-20).
 *          TYPES.consent 는 readOnly: true 그대로라 add·update 는 계속 read_only 로 막지만,
 *          deletable: true 를 두어 action:"delete" type:"consent" 만 deleteRow 가 허용한다.
 *          expect 대조는 고객명=성명 · 전화번호=연락처 로 하며, expect 가 비었거나 시트 값과 다르면
 *          row_mismatch 로 거부한다. 일치할 때만 sheet.deleteRow(row) 후 doPost 가 flushCache().
 *    · v31: 타이어 재고('타이어재고' 탭 — 규격 · 유형 · 수량 · 최소수량 · 가격 · 메모 · 수정일시) 지원 (2026-12-26).
 *          - 완성차 재고('재고관리표 ver2')와 완전히 분리된 탭. 탭이 없으면 ensureTireSheet_() 가
 *            머리글(굵게·고정 1행)과 함께 만들고, 있지만 머리글이 비어 있으면 머리글만 채운다.
 *          - GET action=boot / recent / all / tab&tab=tire 응답에 tires 를 함께 돌려준다(작은 표라 fast 캐시에 포함).
 *          - POST action: tire_add(규격 없으면 새 줄 · 이미 있으면 그 규격 줄 갱신) ·
 *            tire_save(row 또는 expect.규격 대조 뒤 한 줄 갱신 · 없으면 추가) ·
 *            tire_adjust(row/규격의 수량에 +delta 또는 수량 직접 설정) ·
 *            tire_delete(row/규격 + expect.규격 대조 뒤 deleteRow).
 *          - action:"add"|"update"|"delete" + type:"tire" 도 TYPE_ALIAS 로 함께 지원.
 *          - 타이어 쓰기가 성공하면 flushCache() 로 다음 boot 가 새 목록을 바로 받는다.
 *          CACHE_VER ymops19 → ymops20 (응답에 tires 추가).
 *    · v32: 타이어재고 탭 8열로 확장 — 브랜드 · 종류 · 크기 · 수량 · 최소수량 · 가격 · 메모 · 수정일시 (2026-12-26).
 *          - 옛 v31 의 '규격' → '크기', '유형' → '종류' 로 바꾸고 맨 앞에 '브랜드' 를 더했다.
 *          - 타이어 한 줄의 이름은 브랜드 + 종류 + 크기 조합이다. 같은 크기라도 브랜드가 다르면
 *            (예: 켄다 27.5 / 슈발베 27.5) 다른 줄로 찾는다. tire_add · tire_save(row 없음) · tire_adjust 의
 *            규격 찾기는 세 값을 함께 대조하고, expect 는 준 값만 대조한다(브랜드 · 종류 · 크기, 없으면 크기).
 *          - tire_add · tire_save · tire_adjust · tire_delete 모두 브랜드 · 종류 · 크기를 쓴다.
 *          CACHE_VER ymops20 → ymops21 (헤더·열 매핑이 바뀜).
 *    · v33: 타이어재고 탭을 4열로 단순화 — 브랜드 | 규격 | 수량 | 메모 (2026-12-26).
 *          - 종류 · 최소수량 · 가격 · 수정일시 열을 없앴다. 부족 기준은 앱 쪽 기본 최소 5개 고정 규칙이다.
 *          - 규격 은 옛 크기 · 사이즈 · 규격 을 모두 받고, 브랜드 는 제조사 · 메이커 도 받는다.
 *          - 타이어 한 줄의 이름은 브랜드 + 규격 조합이다 (같은 27.5 라도 켄다와 슈발베는 다른 줄).
 *            tire_add · tire_save(row 없음) · tire_adjust 의 찾기는 두 값을 함께 대조하고,
 *            expect 는 준 값만 대조한다(브랜드 · 규격).
 *          - tire_add · tire_save · tire_adjust · tire_delete 모두 브랜드 · 규격 · 수량 · 메모 4칸만 기록한다.
 *          CACHE_VER ymops21 → ymops22 (헤더·열 매핑이 바뀜).
 *    · v34: 타이어 탭 분리 — '클린쳐타이어'(옛 이름 '타이어재고' fallback) + '폴드타이어' 두 탭 지원 (2026-12-28).
 *          - 시트 탭이 7열 구조로 바뀌었다: 인치 | 브랜드 | 규격 | 총수량 | 1층 | 4층 | 메모.
 *            · 읽기: 수량 은 '총수량' 열(수식 계산값)에서, 또는 옛 4열 탭이면 '수량' 열에서 그대로 읽는다.
 *            · 쓰기: 7열 탭에서는 수량을 '1층'(E) 에 적고 4층 값은 건드리지 않는다. 인치(A)·총수량 수식(D)도 함께 채운다.
 *          - TYPES.tire.tab = "클린쳐타이어" · fallbacks: ["타이어재고"] · TYPES.foldtire.tab = "폴드타이어".
 *          - GET boot / recent / all / tab 응답에 foldTires 를 함께 돌려준다 (tires 는 클린쳐타이어).
 *          - POST tire_add · tire_save · tire_adjust · tire_delete 에 body.tab = "fold" 를 주면 '폴드타이어' 탭을 다룬다.
 *            폴드타이어는 같은 브랜드·규격에 모델명(메모)이 다르면 다른 줄이므로 찾기·대조(expect)에 메모까지 쓴다.
 *          CACHE_VER ymops22 → ymops23 (탭 이름·열 매핑·응답 키 변경).
 *    · v35: 슈즈 재고 — '슈즈' 탭(7열: 브랜드 | 구분 | 모델명 | 사이즈 | 색상 | 수량 | 메모) 읽고 쓰기 (2026-12-28).
 *          - TYPES.shoes = 탭 "슈즈" · 브랜드 · 구분 · 모델명 · 사이즈 · 색상 · 수량 · 메모 7열.
 *            한 줄의 이름은 브랜드 + 구분 + 모델명 + 사이즈 + 색상 (메모는 이름에 넣지 않는다).
 *          - GET boot / recent / all / tab 응답에 shoes 를 함께 돌려준다 (S.shoes).
 *          - POST shoe_add · shoe_save · shoe_adjust · shoe_delete 로 '슈즈' 탭을 읽고 쓴다.
 *            슈즈 탭이 없으면 7열 머리글과 함께 새로 만든다.
 *          - 라이브 재배포는 하지 않음 — 코드만 준비(v35). CACHE_VER ymops23 → ymops24.
 *    · v36: 슈즈 소비자가 · 가격비고 2열 추가 (2026-12-28).
 *          - TYPES.shoes = 9열 [브랜드 · 구분 · 모델명 · 사이즈 · 색상 · 수량 · 메모 · 소비자가 · 가격비고].
 *            · 소비자가 헤더 별칭: 소비자가 · 소비자가격 · 가격 / 가격비고 별칭: 가격비고 · 가격메모 · 비고.
 *            · 기존 7열 '슈즈' 탭과 하위호환: H · I 열이 없으면 mapOf 가 그 두 열을 건너뛰어 읽기는 빈값,
 *              쓰기는 7열만 기록한다. 새 탭을 만들 때만 SHOE_HEADERS 9열 머리글을 쓴다.
 *          - shoeRecordOf_ 가 소비자가(숫자) · 가격비고(문자) 를 함께 읽고 쓴다.
 *          - CACHE_VER ymops24 → ymops25 (열 구성 변경 · 헤더 매핑 캐시 비움).
 *    · v37: 맨 아래 빈 여분 행 자동 +50줄 버퍼 (2026-12-29).
 *          - 사용자 요청: "시트도 알아서 계속 여분행 늘려주면 안되나?? 한 50줄씩".
 *          - ensureBufferRows_(sheet, targetRow, minBuffer=50) — 새 줄을 쓰기 전에
 *            sheet.getMaxRows() - targetRow < 50 이면 sheet.insertRowsAfter(sheet.getMaxRows(), 50) 로
 *            시트 맨 아래 빈 여분 행만 50줄 늘린다. 기존 데이터·수식·서식·셀 값은 건드리지 않는다.
 *            시트 한도 등으로 늘리지 못해도 try/catch 로 기록은 그대로 진행한다.
 *          - 적용 지점: doPost action:"add"(정비·판매·업무) · stock_add · tire_add(클린쳐·폴드) ·
 *            shoe_add · appendStockLog(재고이력).
 *          - 응답 형식·열 구조는 그대로라 CACHE_VER ymops25 유지.
 *    · v38: 발주 기록('발주내역' 탭 — 9열) 지원 코드 준비 (2026-12-29).
 *          - 9열: A 날짜 | B 수입사 | C 구분 | D 품목명 | E 수량 | F 단가 | G 금액 | H 상태(발주완료/입고완료) | I 메모 *          - TYPES.orders · TYPE_ALIAS(order/orders/발주/발주내역/발주기록 → orders).
 *          - 사용자 지시: "시트 페이지도 기존에 업무어플쓰는 시트에 페이지 따로 만들고"
 *            (탭 gid=915116077 — 별도 작업으로 생성 완료 · 라이브 Apps Script 재배포는 별도 지시 시).
 *          - ★ G열(금액)에는 =IF(OR(E2="",F2=""),"",E2*F2) 수식이 2~101행에 미리 깔려 있어
 *            getLastRow() 가 101로 잡힌다. 그래서 새 발주 행은 appendRow·getLastRow()+1 을 쓰지 않고,
 *            orderFirstEmptyRow_() 로 A열(날짜)·D열(품목명)이 둘 다 빈 첫 행을 2행부터 찾는다.
 *            쓰기는 A:F · H:I 열만 하고 G열 수식은 건드리지 않는다(수식이 없는 새 행에만 같은 금액 수식을 넣음).
 *          - H열 헤더명은 '상태' (허용값 발주완료 / 입고완료).
 *          - boot·recent·all 응답에는 넣지 않는다(시작 속도 유지 — action=tab&tab=orders 로 읽음).
 *          - 기존 탭 열 매핑·응답 형식은 그대로라 CACHE_VER ymops25 유지.
 * ============================================================
 */

var TOKEN = "REPLACE_WITH_SECRET_TOKEN"; // 편집기에서만 실제 값으로 바꿀 것. 자리표시자면 전부 거부.

/* 연결할 스프레드시트 ID. 비우면 이 스크립트가 붙어 있는 시트를 쓴다. */
var BOOK_ID = "1hCmwv6QSTEP6OQeyYXBnT0encOOr36WBHTpW4Ywy15w";

/* 읽기 캐시 유지 시간(초). 시트를 직접 고쳐도 onEdit 이 즉시 비운다.
   쓰기(doPost)나 onEdit 이 없으면 캐시를 그대로 재사용하므로 앱을 열 때 빠르다. */
var CACHE_SEC = 21600;

/* 캐시 조각 하나의 최대 길이(문자). CacheService 100KB/키 상한 안쪽. */
var CACHE_CHUNK = 90000;
/* 캐시 한 벌에 쓸 수 있는 최대 조각 수 (90,000자 × 8 = 720,000자) */
var CACHE_SLOTS = 8;
/* 캐시 키 버전 (형식이 바뀌면 올린다) */
var CACHE_VER = "ymops25";
/* v37: 새 기록을 쓰기 전에 시트 맨 아래 빈 여분 행을 이만큼(50줄) 늘려 둔다 */
var ROW_BUFFER_MIN = 50;

/* action=recent / action=boot 가 돌려주는 최근 행 수 */
var RECENT_REPAIR = 80;
var RECENT_SALES = 50;
var BOOT_REPAIR = 50;
var BOOT_SALES = 30;
var BOOT_TASKS = 30;
var BOOT_CONSENT = 25;
var RECENT_CONSENT = 30;
/* v29: action=tab&tab=consent&limit=N 가 한 번에 돌려주는 최대 행 수 */
var CONSENT_TAIL_MAX = 100;

/* 앱이 보내는 type 이름 → 탭 정의 (sale/task 단수형도 받아 준다) */
var TYPE_ALIAS = {
  repair: "repair",
  sales: "sales",
  sale: "sales",
  inventory: "inventory",
  tasks: "tasks",
  task: "tasks",
  consent: "consent",
  agreement: "consent",
  agreements: "consent",
  stock_log: "stock_log",
  stocklog: "stock_log",
  inventorylog: "stock_log",
  tire: "tire",
  tires: "tire",
  tire_stock: "tire",
  타이어: "tire",
  타이어재고: "tire",
  clincher: "tire",
  foldtire: "foldtire",
  foldtires: "foldtire",
  폴드타이어: "foldtire",
  shoe: "shoes",
  shoes: "shoes",
  슈즈: "shoes",
  /* v38: 발주 기록 — '발주내역' 탭 */
  order: "orders",
  orders: "orders",
  발주: "orders",
  발주내역: "orders",
  발주기록: "orders"
};

/*
  TYPES — 시트 탭과 열 매핑
    tab    : 시트 탭 이름 (정확히 이 이름의 탭을 찾는다)
    cols   : 앱이 쓰는 열 이름 k / 시트에서 찾을 이름 후보 h (앞에서부터 먼저 맞는 것)
             pos 가 있으면 헤더 글자가 비어 있는 열도 위치로 잡는다 (예: 재고관리표 A열)
    date   : 앱이 'yyyy-MM-dd' 로 보내는 값을 시트에는 진짜 날짜로 넣을 열
    need   : 이 열이 비어 있는 행은 목록에서 뺀다 (재고: 모델 없는 빈 줄 제외)
    bounds : 이 열들 중 하나라도 내용이 있어야 실제 기록 줄로 본다.
             (시트 아래쪽에 미리 깔린 날짜·구분 기본값만 있는 빈 줄을 표 밖으로 본다)
    keyCols: 표의 실제 마지막 행을 찾을 때 먼저 훑는 열
    resid  : 앱이 계산한 잔액·잔금을 시트 수식으로 넣는다 (사장님이 금액을 고치면 자동 재계산)
*/
var TYPES = {
  repair: {
    tab: "정비진행관리",
    cols: [
      { k: "완료일시", h: ["완료일시"] },
      { k: "작업진행사항", h: ["작업진행사항"] },
      { k: "수입사", h: ["수입사(브랜드)", "수입사"] },
      { k: "모델명", h: ["모델명"] },
      { k: "접수내용", h: ["접수내용"] },
      { k: "접수일", h: ["접수일"] },
      { k: "완료예정일", h: ["완료예정일"] },
      { k: "정비부품", h: ["정비부품"] },
      { k: "견적", h: ["견적/처리결과", "견적"] },
      { k: "고객명", h: ["성명", "고객명"] },
      { k: "전화번호", h: ["전화번호"] },
      { k: "결제예정총액", h: ["결제예정총액"] },
      { k: "선금", h: ["선금"] },
      { k: "잔액", h: ["잔액"] },
      { k: "비고", h: ["비고"] },
      { k: "타임스탬프", h: ["타임스탬프", "접수타임스탬프"] }
    ],
    date: ["접수일", "완료예정일"],
    need: [],
    scanSkip: ["완료일시"],
    bounds: ["작업진행사항", "수입사", "모델명", "접수내용", "정비부품", "견적", "고객명", "전화번호", "결제예정총액", "선금", "비고"],
    keyCols: ["모델명", "접수내용"],
    resid: { k: "잔액", a: "결제예정총액", b: "선금", guard: false },
    /* 시각까지 그대로 보존할 열 — normFast 의 날짜 변환으로 시각을 자르지 않는다 */
    time: ["타임스탬프"],
    /* 새 기록(doPost add)을 저장할 때 현재 시각을 자동으로 찍는 열 */
    stamp: "타임스탬프",
    /* 오름차순 시트(옛날 → 최신) — 새 기록은 표의 마지막 기록 줄 바로 아래에 붙인다 (v20) */
    bottomAdd: true
  },

  sales: {
    tab: "자전거판매 현황표",
    cols: [
      { k: "완료일시", h: ["완료일시"] },
      { k: "구분", h: ["구분"] },
      { k: "수입사", h: ["수입사"] },
      { k: "내용", h: ["내용"] },
      { k: "계약일", h: ["계약일"] },
      { k: "예정일", h: ["예정일"] },
      { k: "모델명", h: ["모델명(사이즈,규격)", "모델명"] },
      { k: "진행메모", h: ["진행메모"] },
      { k: "고객명", h: ["성명", "고객명"] },
      { k: "전화번호", h: ["전화번호"] },
      { k: "결제총액", h: ["결제총액"] },
      { k: "입금액", h: ["입금액"] },
      { k: "잔금", h: ["잔금"] },
      { k: "비고", h: ["비고"] }
    ],
    date: ["계약일", "예정일"],
    need: [],
    scanSkip: ["완료일시", "잔금"],
    bounds: ["내용", "모델명", "진행메모", "고객명", "전화번호", "결제총액", "입금액", "비고"],
    keyCols: ["모델명", "내용"],
    resid: { k: "잔금", a: "결제총액", b: "입금액", guard: true },
    /* 오름차순 시트(옛날 → 최신) — 새 기록은 표의 마지막 기록 줄 바로 아래에 붙인다 (v20) */
    bottomAdd: true
  },

  inventory: {
    tab: "재고관리표 ver2",
    cols: [
      { k: "카테고리", h: ["카테고리", "대분류"], pos: 0 },
      { k: "제조사", h: ["제조사"] },
      { k: "연식", h: ["MY", "연식"] },
      { k: "모델명", h: ["모델", "모델명"] },
      { k: "색상", h: ["색상"] },
      { k: "사이즈", h: ["사이즈"] },
      { k: "1층", h: ["1층재고", "1층"] },
      { k: "복층", h: ["복층재고", "복층"] },
      { k: "2층조립", h: ["2층조립"] },
      { k: "4층박스", h: ["4층박스"] },
      { k: "총재고", h: ["총재고"] },
      { k: "권장소비자가격", h: ["권장소비자가격", "권장 소비자가"] },
      { k: "프레임", h: ["옵션1(프레임)", "옵션1(프레임&포크)", "프레임"] },
      { k: "변속", h: ["옵션2(변속)", "변속"] },
      { k: "브레이크", h: ["옵션3(브레이크)", "브레이크"] },
      { k: "무게", h: ["옵션4(무게,비고)", "무게"] },
      { k: "권장키", h: ["옵션5(권장키)", "권장키"] },
      { k: "비고", h: ["비고"] },
      { k: "관련링크", h: ["관련링크"] }
    ],
    date: [],
    need: ["모델명"],
    bounds: ["모델명"],
    keyCols: ["모델명"],
    resid: null,
    /* 시트에 총재고 열이 없으면 위치별 합계로 채운다 */
    sum: { k: "총재고", parts: ["1층", "복층", "2층조립", "4층박스"] }
  },

  tasks: {
    tab: "업무리포트",
    cols: [
      { k: "구분", h: ["구분"] },
      { k: "범주", h: ["범주"] },
      { k: "진행업무", h: ["진행업무"] },
      { k: "시작일", h: ["시작(예정일)", "시작일"] },
      { k: "마감일", h: ["마감(예정일)", "마감일"] },
      { k: "진행메모", h: ["진행메모"] },
      { k: "담당자", h: ["담당자"] },
      { k: "비고", h: ["비고(근무자코맨트)", "비고(근무자코멘트)", "비고"] }
    ],
    date: ["시작일", "마감일"],
    need: [],
    scanSkip: [],
    bounds: ["진행업무", "범주", "시작일", "마감일", "진행메모", "담당자", "비고"],
    keyCols: ["진행업무"],
    resid: null
  },

  /* 정비동의서 — 구글 폼 응답 원본 그대로 읽기 전용.
     헤더: 타임스탬프 · 고객확인란 · 성명 · 연락처 · 연령대 · 정비 접수 방문 일자 · 비고 · 2열 · 3열 · 4열 · 5열 · 1열 · V3 레코드 ID
     전화번호의 앞 0 이 사라지지 않도록 text:true (숫자 변환 안 함) */
  consent: {
    tab: "정비동의서",
    cols: [
      { k: "타임스탬프", h: ["타임스탬프"] },
      { k: "동의", h: ["고객확인란", "동의여부"] },
      { k: "고객명", h: ["성명", "고객명"] },
      { k: "전화번호", h: ["연락처", "전화번호"] },
      { k: "연령대", h: ["연령대"] },
      { k: "방문일", h: ["정비 접수 방문 일자", "방문일"] },
      { k: "비고", h: ["비고"] },
      { k: "참고2", h: ["2열"] },
      { k: "참고3", h: ["3열"] },
      { k: "참고4", h: ["4열"] },
      { k: "참고5", h: ["5열"] },
      { k: "참고1", h: ["1열"] },
      { k: "레코드ID", h: ["V3 레코드 ID", "V3레코드ID", "레코드ID"] }
    ],
    date: [],
    need: [],
    scanSkip: [],
    bounds: ["타임스탬프", "동의", "고객명", "전화번호", "연령대", "방문일", "비고", "참고1", "참고2", "참고3", "참고4", "참고5", "레코드ID"],
    keyCols: ["타임스탬프", "고객명"],
    resid: null,
    text: true,
    readOnly: true,
    /* v30: 읽기 전용 탭이지만 action:"delete" 삭제만은 허용한다 (expect: 고객명=성명, 전화번호=연락처) */
    deletable: true
  },

  /* 재고 변경 이력 (v19) — 재고 조정(action:"stock") 때 appendStockLog 가 한 줄씩 덧붙인다.
     boot / recent / all 에는 절대 넣지 않고, action=tab&tab=stock_log 로 최근 줄만 읽는다. */
  stock_log: {
    tab: "재고이력",
    cols: [
      { k: "일시", h: ["일시", "타임스탬프"] },
      { k: "모델명", h: ["모델명", "모델"] },
      { k: "수입사", h: ["수입사", "제조사", "브랜드"] },
      { k: "위치", h: ["위치"] },
      { k: "변경전", h: ["변경전"] },
      { k: "변경후", h: ["변경후"] },
      { k: "차이", h: ["차이"] },
      { k: "담당자", h: ["담당자"] },
      { k: "비고", h: ["비고"] },
      { k: "색상", h: ["색상"] },
      { k: "사이즈", h: ["사이즈", "규격"] }
    ],
    date: [],
    time: ["일시"],
    need: [],
    scanSkip: [],
    bounds: ["일시", "모델명", "위치", "변경전", "변경후", "차이", "담당자"],
    keyCols: ["일시"],
    resid: null,
    readOnly: true
  },

  /* v33: 타이어 재고 — 완성차 재고(재고관리표 ver2)와 완전히 분리한 탭.
     v34: '클린쳐타이어' 탭(옛 이름 '타이어재고' fallback) · 7열 시트(인치·브랜드·규격·총수량·1층·4층·메모)를 읽고 쓴다.
     논리 열은 그대로 브랜드 · 규격 · 수량 · 메모 4칸 — 수량 은 7열 시트의 '총수량'(계산값)에서 읽는다. */
  tire: {
    tab: "클린쳐타이어",
    fallbacks: ["타이어재고"],
    cols: [
      { k: "브랜드", h: ["브랜드", "제조사", "메이커"] },
      { k: "규격", h: ["규격", "크기", "사이즈"] },
      { k: "수량", h: ["수량", "재고", "총수량"] },
      { k: "메모", h: ["메모"] }
    ],
    date: [],
    time: [],
    need: ["규격"],
    scanSkip: [],
    bounds: ["규격"],
    keyCols: ["규격"],
    resid: null
  },
  /* v34: 폴드타이어 — '폴드타이어' 탭. 클린쳐타이어와 같은 7열 구조이고 완전히 분리된 목록이다.
     같은 브랜드·규격이라도 모델명(메모)이 다르면 다른 줄이므로 찾기·대조에 메모까지 쓴다(memoKey). */
  foldtire: {
    tab: "폴드타이어",
    memoKey: true,
    cols: [
      { k: "브랜드", h: ["브랜드", "제조사", "메이커"] },
      { k: "규격", h: ["규격", "크기", "사이즈"] },
      { k: "수량", h: ["수량", "재고", "총수량"] },
      { k: "메모", h: ["메모"] }
    ],
    date: [],
    time: [],
    need: ["규격"],
    scanSkip: [],
    bounds: ["규격"],
    keyCols: ["규격"],
    resid: null
  },
  /* v38: 발주 기록 — '발주내역' 탭. 9열(날짜 · 수입사 · 구분 · 품목명 · 수량 · 단가 · 금액 · 상태 · 메모).
     G열(금액)은 시트에 미리 깔린 수식 =IF(OR(E="",F=""),"",E*F) 이 계산하므로 앱이 값을 덮어쓰지 않는다
     (orderAdd 가 A:F · H:I 만 쓰고 G열 수식은 그대로 둔다). H열 헤더명은 '상태' (발주완료 / 입고완료). */
  orders: {
    tab: "발주내역",
    cols: [
      { k: "날짜", h: ["날짜"] },
      { k: "수입사", h: ["수입사"] },
      { k: "구분", h: ["구분"] },
      { k: "품목명", h: ["품목명"] },
      { k: "수량", h: ["수량"] },
      { k: "단가", h: ["단가"] },
      { k: "금액", h: ["금액"] },
      { k: "상태", h: ["상태", "입고상태"] },
      { k: "메모", h: ["메모"] }
    ],
    date: ["날짜"],
    time: [],
    need: ["품목명"],
    scanSkip: ["금액"],
    bounds: ["날짜", "수입사", "구분", "품목명", "수량", "단가", "상태", "메모"],
    keyCols: ["날짜", "품목명"],
    resid: null
    /* v38: 새 행은 orderAdd() 가 A열(날짜)·D열(품목명)이 빈 첫 행을 찾아 A:F · H:I 만 쓰므로 bottomAdd 를 쓰지 않는다 */
  },
  /* v36: 슈즈 — '슈즈' 탭. 9열(브랜드 · 구분 · 모델명 · 사이즈 · 색상 · 수량 · 메모 · 소비자가 · 가격비고).
     한 줄의 이름은 브랜드 + 구분 + 모델명 + 사이즈 + 색상 (메모·가격은 이름에 넣지 않는다).
     기존 7열 탭은 H·I 열 소비자가·가격비고가 없어도 그대로 읽고 쓴다(하위호환). */
  shoes: {
    tab: "슈즈",
    cols: [
      { k: "브랜드", h: ["브랜드"] },
      { k: "구분", h: ["구분"] },
      { k: "모델명", h: ["모델명"] },
      { k: "사이즈", h: ["사이즈"] },
      { k: "색상", h: ["색상"] },
      { k: "수량", h: ["수량", "재고"] },
      { k: "메모", h: ["메모"] },
      { k: "소비자가", h: ["소비자가", "소비자가격", "가격"] },
      { k: "가격비고", h: ["가격비고", "가격메모", "비고"] }
    ],
    date: [], time: [], need: ["모델명"], scanSkip: [], bounds: ["모델명"], keyCols: ["모델명"], resid: null
  }
};

var STOCK_LOG_TAB = "재고이력";
var STOCK_LOG_HEADERS = ["일시", "모델명", "수입사", "위치", "변경전", "변경후", "차이", "담당자", "비고", "색상", "사이즈"];
var STOCK_LOG_READ = 300;
/* v33: 타이어재고 탭 머리글 — 브랜드 | 규격 | 수량 | 메모 (옛 4열 탭 호환) */
/* v34: 탭 이름은 '클린쳐타이어'(옛 '타이어재고' 도 fallback 으로 찾는다) · '폴드타이어' 탭 추가 */
var TIRE_TAB = "클린쳐타이어";
var TIRE_OLD_TAB = "타이어재고";
var TIRE_HEADERS = ["브랜드", "규격", "수량", "메모"];
var FOLD_TIRE_TAB = "폴드타이어";
/* v34: 새 탭을 만들 때 쓰는 7열 머리글 — 인치 | 브랜드 | 규격 | 총수량 | 1층 | 4층 | 메모 */
var TIRE7_HEADERS = ["인치", "브랜드", "규격", "총수량", "1층", "4층", "메모"];
/* v36: 슈즈 탭 머리글 — 브랜드 | 구분 | 모델명 | 사이즈 | 색상 | 수량 | 메모 | 소비자가 | 가격비고 */
var SHOE_TAB = "슈즈";
var SHOE_HEADERS = ["브랜드", "구분", "모델명", "사이즈", "색상", "수량", "메모", "소비자가", "가격비고"];

/* 예전 이름 (다른 코드에서 참고할 때) */
var SHEETS = {};

/* ---------------------------------------------------------- 시트 열기 */
var BOOK_CACHE = null; /* 한 실행 안에서 openById 를 한 번만 */
function book() {
  if (BOOK_CACHE) return BOOK_CACHE;
  if (BOOK_ID) {
    try {
      BOOK_CACHE = SpreadsheetApp.openById(BOOK_ID);
      return BOOK_CACHE;
    } catch (err) {
      /* 열 수 없으면 아래 getActive 로 넘어간다 */
    }
  }
  var active = SpreadsheetApp.getActive();
  if (active) { BOOK_CACHE = active; return active; }
  throw new Error("시트를 열 수 없습니다. BOOK_ID 와 공유 권한을 확인하세요: " + BOOK_ID);
}

/* ---------------------------------------------------------- 잠금 */
function tokenOk(given) {
  var want = String(TOKEN || "");
  if (!want || want === "REPLACE_WITH_SECRET_TOKEN") return false; // 잠금 미설정 → 전부 거부
  var g = String(given || "");
  if (g.length !== want.length) return false;
  var diff = 0;
  for (var i = 0; i < want.length; i++) diff |= (g.charCodeAt(i) ^ want.charCodeAt(i));
  return diff === 0;
}

function deny() {
  return out({ ok: false, error: "unauthorized", message: "잠금 토큰이 없거나 맞지 않습니다" });
}

/* ---------------------------------------------------------- 읽기 */
function doGet(e) {
  var p = (e && e.parameter) || {};
  if (!tokenOk(p.token)) return deny(); // 시트를 읽기 전에 돌려보낸다
  var compact = String(p.compact || "") === "1";
  var fresh = String(p.fresh || "") === "1";
  var action = String(p.action || "all");
  try {
    if (action === "boot") {
      var boot = getBootCompact(fresh);
      return out({
        ok: true,
        generatedAt: iso(new Date()),
        compact: true,
        boot: true,
        book: BOOK_ID,
        repair: boot.repair,
        sales: boot.sales,
        tasks: boot.tasks,
        consent: boot.consent,
        tires: boot.tires,
        foldTires: boot.foldTires,
        shoes: boot.shoes
      });
    }
    if (action === "recent") {
      var rec = getRecentCompact(fresh);
      return out({
        ok: true,
        generatedAt: iso(new Date()),
        compact: true,
        recent: true,
        book: BOOK_ID,
        repair: rec.repair,
        sales: rec.sales,
        tasks: rec.tasks,
        consent: rec.consent,
        tires: rec.tires,
        foldTires: rec.foldTires,
        shoes: rec.shoes
      });
    }
    if (action === "attendance") {
      /* v17: 출퇴근은 앱 기기에만 저장한다 — 시트를 읽지 않는다 */
      return out({ ok: true, generatedAt: iso(new Date()), compact: true, localOnly: true, book: BOOK_ID, message: "출퇴근은 앱 기기에만 저장합니다", data: { rows: [], staff: [] } });
    }
    if (action === "tab") {
      var tabType = TYPE_ALIAS[p.tab] || p.tab;
      if (tabType === "attendance") {
        return out({ ok: true, generatedAt: iso(new Date()), compact: true, localOnly: true, book: BOOK_ID, message: "출퇴근은 앱 기기에만 저장합니다", data: { rows: [], staff: [] } });
      }
      if (!TYPES[tabType]) return out({ ok: false, message: "알 수 없는 tab: " + p.tab });
      var gotTab = null;
      var lim = Math.floor(Number(p.limit)) || 0;
      if (tabType === "stock_log") {
        /* 재고 이력은 필요할 때만 — 시트 맨 아래 최근 STOCK_LOG_READ 줄만 읽는다 (boot/recent/all 에는 없음) */
        gotTab = readTailCompact("stock_log", STOCK_LOG_READ);
      } else if (tabType === "consent" && lim > 0) {
        /* v29: 정비동의서 가벼운 확인 — CacheService 를 건너뛰고 맨 아래 최근 lim 행만 읽는다 */
        if (lim > CONSENT_TAIL_MAX) lim = CONSENT_TAIL_MAX;
        gotTab = readConsentTail(lim);
      } else {
        if (!fresh) {
          var cachedAll = cacheGetJSON(scriptCache(), cacheBase("all"));
          var tabCacheKey = tabType === "foldtire" ? "foldTires" : tabType; /* v34: 폴드타이어 캐시 키 */
          if (cachedAll && cachedAll[tabCacheKey]) gotTab = cachedAll[tabCacheKey];
        }
        if (!gotTab) gotTab = readSheetCompact(tabType);
      }
      var tabResp = {
        ok: true,
        generatedAt: iso(new Date()),
        compact: true,
        tab: tabType,
        book: BOOK_ID,
        data: gotTab
      };
      if (tabType === "inventory") tabResp.rules = getStockRules().lists; /* v26: 드롭다운 목록 */
      if (tabType === "consent" && lim > 0) {
        var lr = (gotTab.rows && gotTab.rows.length) ? gotTab.rows[gotTab.rows.length - 1] : null;
        tabResp.meta = {
          fresh: true,
          limit: lim,
          returned: gotTab.rows ? gotTab.rows.length : 0,
          lastRow: lr ? lr[lr.length - 1] : 0,
          lastStamp: lr ? String(lr[0] || "") : ""
        };
      }
      return out(tabResp);
    }

    var all = getAllCompact(fresh);
    if (compact) {
      return out({
        ok: true,
        generatedAt: iso(new Date()),
        compact: true,
        book: BOOK_ID,
        repair: all.repair,
        sales: all.sales,
        inventory: all.inventory,
        tasks: all.tasks,
        consent: all.consent,
        tires: all.tires,
        foldTires: all.foldTires,
        shoes: all.shoes,
        rules: getStockRules().lists
      });
    }

    return out({
      ok: true,
      generatedAt: iso(new Date()),
      compact: false,
      book: BOOK_ID,
      repair: legacyRows(all.repair),
      sales: legacyRows(all.sales),
      inventory: legacyRows(all.inventory),
      tasks: legacyRows(all.tasks),
      consent: legacyRows(all.consent),
      tires: legacyRows(all.tires),
      foldTires: legacyRows(all.foldTires),
      shoes: legacyRows(all.shoes),
      rules: getStockRules().lists
    });
  } catch (err) {
    return out({ ok: false, message: String(err) });
  }
}

function doPost(e) {
  var p = (e && e.parameter) || {};
  var body = {};
  try {
    if (e && e.postData && e.postData.contents) body = JSON.parse(e.postData.contents);
  } catch (parseErr) {
    body = {};
  }
  if (!body || typeof body !== "object") body = {};
  /* 주소의 ?token= 또는 본문의 token 중 하나만 맞으면 통과 */
  if (!tokenOk(p.token || body.token)) return deny(); // 시트를 건드리기 전에 돌려보낸다

  var lock = LockService.getScriptLock();
  try {
    lock.waitLock(20000);

    var action = body.action || "add";
    if (action === "stock") {
      var setRes = setStock(body);
      var n = (setRes && setRes.updated) || 0;
      /* v19: 재고 조정과 함께 재고이력 탭에 변경 이력을 덧붙인다 (시트에서 해당 재고 행을 찾았을 때만) */
      var logged = n > 0 ? appendStockLog(body.logs || body.log) : 0;
      flushCache(); /* 다음 읽기가 새 재고를 받도록 */
      /* v24: 쓰지 못했으면 이유(error)와 시트 현재 값(current)을 함께 돌려준다 */
      if (!n) return out({ ok: true, updated: 0, logged: 0, error: (setRes && setRes.error) || "row_not_found", message: (setRes && setRes.message) || "", current: (setRes && setRes.current) || null, row: (setRes && setRes.row) || 0 });
      return out({ ok: true, updated: n, logged: logged, row: (setRes && setRes.row) || 0, current: (setRes && setRes.current) || null });
    }
    if (action === "stock_add") {
      /* v25: 새 상품 줄 추가 — 표의 실제 마지막 기록 줄 바로 아래에 만든다 */
      var addRes = addStock(body);
      if (addRes && addRes.ok) {
        try { addRes.logged = appendStockLog(stockAddLogs(addRes.record, body.staff)); } catch (logErr) { addRes.logged = 0; }
        flushCache(); /* 다음 boot·inventory 읽기에 새 상품이 바로 보이게 */
      }
      return out(addRes);
    }
    if (action === "stock_edit") {
      /* v25: 기존 상품 정보 수정 — row 의 상품(expect)이 그대로일 때만 지정된 정보 열만 고친다 */
      var editRes = editStock(body);
      if (editRes && editRes.ok && editRes.updated > 0) flushCache();
      return out(editRes);
    }
    /* v31: 타이어 재고 — tire_add / tire_save / tire_adjust / tire_delete */
    if (action === "tire_add") {
      var tireAddRes = tireAdd(body);
      if (tireAddRes && tireAddRes.ok) flushCache();
      return out(tireAddRes);
    }
    if (action === "tire_save") {
      var tireSaveRes = tireSave(body);
      if (tireSaveRes && tireSaveRes.ok) flushCache();
      return out(tireSaveRes);
    }
    if (action === "tire_adjust") {
      var tireAdjRes = tireAdjust(body);
      if (tireAdjRes && tireAdjRes.ok) flushCache();
      return out(tireAdjRes);
    }
    if (action === "tire_delete") {
      var tireDelRes = tireDelete(body);
      if (tireDelRes && tireDelRes.ok) flushCache();
      return out(tireDelRes);
    }
    /* v35: 슈즈 재고 — shoe_add / shoe_save / shoe_adjust / shoe_delete */
    if (action === "shoe_add") {
      var shoeAddRes = shoeAdd(body);
      if (shoeAddRes && shoeAddRes.ok) flushCache();
      return out(shoeAddRes);
    }
    if (action === "shoe_save") {
      var shoeSaveRes = shoeSave(body);
      if (shoeSaveRes && shoeSaveRes.ok) flushCache();
      return out(shoeSaveRes);
    }
    if (action === "shoe_adjust") {
      var shoeAdjRes = shoeAdjust(body);
      if (shoeAdjRes && shoeAdjRes.ok) flushCache();
      return out(shoeAdjRes);
    }
    if (action === "shoe_delete") {
      var shoeDelRes = shoeDelete(body);
      if (shoeDelRes && shoeDelRes.ok) flushCache();
      return out(shoeDelRes);
    }
    if (action === "update") {
      var res = updateRow(body);
      if (res && res.ok) flushCache(); /* 고친 행이 다음 읽기에 바로 보이게 */
      return out(res);
    }
    if (action === "delete") {
      /* v22: 정비·판매 기록 줄을 시트에서 실제로 지운다 (아래 deleteRow)
         v30: 정비동의서(consent)도 deletable 이라 삭제할 수 있다 */
      var del = deleteRow(body);
      if (del && del.ok) flushCache(); /* 지운 뒤 행 번호가 하나씩 당겨진다 → 캐시를 비운다 */
      return out(del);
    }
    if (action === "attendance") {
      /* v17: 출퇴근 시트 연동 해제 — 시트를 쓰지 않는다 */
      return out({ ok: false, error: "local_only", message: "출퇴근은 앱 기기에만 저장합니다" });
    }

    var type = TYPE_ALIAS[body.type] || body.type;
    var def = TYPES[type];
    if (!def) return out({ ok: false, message: "알 수 없는 type: " + body.type });
    if (def.readOnly) return out({ ok: false, error: "read_only", message: "읽기 전용 탭입니다: " + def.tab });
    /* v38: 발주내역 — G열 금액 수식(2~101행)을 지키려고 A·D열이 빈 첫 행을 찾아 A:F · H:I 만 쓴다 */
    if (type === "orders") return out(orderAdd(body));
    /* v31: 타이어재고 탭은 없으면 머리글과 함께 만든다 (다른 탭은 만들지 않는다) */
    var sheet = tabOf(def) || (def === TYPES.tire ? ensureTireSheet_() : (def === TYPES.foldtire ? ensureFoldTireSheet_() : null));
    if (!sheet) return out({ ok: false, message: "시트가 없습니다: " + def.tab });

    var ix = mapOf(sheet, def);           /* 앱 열 이름 → 시트 열 번호(0부터) */
    var rec = body.record || {};
    var last = sheet.getLastColumn();
    var row = [];
    for (var c = 0; c < last; c++) row.push("");
    for (var i = 0; i < def.cols.length; i++) {
      var k = def.cols[i].k;
      var at = ix[k];
      if (at === undefined) continue;
      var v = rec[k];
      if (v === undefined || v === null) v = "";
      if (def.date && def.date.indexOf(k) >= 0 && v !== "") v = toDate(v);
      row[at] = v;
    }

    /* v18: 정비 접수(add)를 저장할 때 현재 시각을 '타임스탬프' 열에 자동으로 찍는다.
       시트 표시 형식은 '실제 완료 일시'와 같은 yyyy-mm-dd hh:mm:ss (Asia/Seoul). */
    if (def.stamp) {
      var stampAt = ix[def.stamp];
      if (stampAt !== undefined) row[stampAt] = new Date();
    }

    /* v20: 시트는 오름차순(옛날 → 최신) — 정비·판매·업무 모두 표의 실제 마지막 기록 줄 바로 아래에
       붙인다. (2행에 끼워 넣지 않고, 중간의 빈 줄로도 들어가지 않는다.)
       바로 위 기록 줄의 서식을 복사해 날짜·금액·타임스탬프 표시 형식을 같게 맞춘다. */
    var target = nextRow(sheet, ix, def);
    ensureBufferRows_(sheet, target, ROW_BUFFER_MIN); /* v37: 빈 여분 행 +50줄 버퍼 */
    if (target > 2) {
      try {
        var fmtCols = Math.max(sheet.getLastColumn(), 1);
        sheet.getRange(target - 1, 1, 1, fmtCols).copyFormatToRange(sheet, 1, fmtCols, target, target);
      } catch (ignoreFmt) { }
      /* 날짜 열 표시 형식은 행마다 제각각(예: m". "d → 12. 17)일 수 있어 새 줄의 날짜·타임스탬프 열은
         yyyy-mm-dd / yyyy-mm-dd hh:mm:ss 로 맞춘다. */
      try {
        for (var di = 0; di < (def.date || []).length; di++) {
          var dat = ix[def.date[di]];
          if (dat !== undefined) sheet.getRange(target, dat + 1).setNumberFormat("yyyy-mm-dd");
        }
        if (def.stamp && ix[def.stamp] !== undefined) {
          sheet.getRange(target, ix[def.stamp] + 1).setNumberFormat("yyyy-mm-dd hh:mm:ss");
        }
      } catch (ignoreFmt2) { }
    }
    /* 잔액·잔금은 사장님이 시트에서 금액을 고쳐도 맞게 수식으로 넣는다 */
    if (def.resid) applyResid(row, ix, def.resid, target);
    /* 그 줄에 이미 들어 있는 사장님 수식(완료 일시 미러·잔금 계산)은 지우지 않고 그대로 둔다 */
    var keep = sheet.getRange(target, 1, 1, row.length).getFormulas()[0];
    for (var f = 0; f < keep.length; f++) if (keep[f]) row[f] = keep[f];
    sheet.getRange(target, 1, 1, row.length).setValues([row]);
    flushCache(); /* 방금 쓴 행이 다음 읽기에 바로 보이게 */
    return out({ ok: true, sheet: def.tab, row: target });
  } catch (err) {
    return out({ ok: false, message: String(err) });
  } finally {
    try { lock.releaseLock(); } catch (ignore) { }
  }
}

/* ---------------------------------------------------------- v38 발주 기록 ('발주내역' 탭, 9열)
   열: A 날짜 | B 수입사 | C 구분 | D 품목명 | E 수량 | F 단가 | G 금액 | H 상태 | I 메모
   ★ G열에는 =IF(OR(E2="",F2=""),"",E2*F2) 수식이 2~101행에 미리 깔려 있어 getLastRow() 가 101 로 잡힌다.
     그래서 새 줄은 getLastRow()+1 이 아니라 A열(날짜)·D열(품목명)이 둘 다 빈 첫 행을 2행부터 찾아
     A:F · H:I 열만 쓰고 G열 수식은 건드리지 않는다(수식이 없는 새 행에만 같은 금액 수식을 넣는다). */
function orderFirstEmptyRow_(sheet, ix) {
  if (!sheet) return 2;
  var aAt = ix["날짜"], dAt = ix["품목명"];
  var cols = [];
  if (aAt !== undefined) cols.push(aAt);
  if (dAt !== undefined && dAt !== aAt) cols.push(dAt);
  if (!cols.length) return nextRow(sheet, ix, TYPES.orders);
  var lastRow = Number(sheet.getLastRow()) || 1;
  var span = Math.max(lastRow - 1, 1);
  var valsA = (aAt !== undefined) ? sheet.getRange(2, aAt + 1, span, 1).getDisplayValues() : null;
  var valsD = (dAt !== undefined) ? sheet.getRange(2, dAt + 1, span, 1).getDisplayValues() : null;
  for (var r = 0; r < span; r++) {
    var a = valsA ? String((valsA[r] && valsA[r][0] != null) ? valsA[r][0] : "").trim() : "";
    var d = valsD ? String((valsD[r] && valsD[r][0] != null) ? valsD[r][0] : "").trim() : "";
    if (!a && !d) return r + 2;
  }
  return Math.max(lastRow, 1) + 1;
}

function orderAdd(body) {
  var def = TYPES.orders;
  var sheet = tabOf(def);
  if (!sheet) return { ok: false, message: "시트가 없습니다: " + def.tab };
  var ix = mapOf(sheet, def);
  var rec = body.record || {};
  var target = orderFirstEmptyRow_(sheet, ix);
  ensureBufferRows_(sheet, target, ROW_BUFFER_MIN); /* v37: 빈 여분 행 +50줄 버퍼 */
  var lastCol = Math.max(Number(sheet.getLastColumn()) || 0, def.cols.length);
  var gAt = ix["금액"];
  var row = [];
  for (var c = 0; c < lastCol; c++) row.push("");
  for (var i = 0; i < def.cols.length; i++) {
    var k = def.cols[i].k;
    if (k === "금액") continue; /* v38: G열 금액 수식은 건드리지 않는다 */
    var at = ix[k];
    if (at === undefined) continue;
    var v = rec[k];
    if (v === undefined || v === null) v = "";
    if (k === "날짜" && v !== "") v = toDate(v);
    row[at] = v;
  }
  var forms = sheet.getRange(target, 1, 1, lastCol).getFormulas()[0] || [];
  var hasG = gAt !== undefined && !!forms[gAt];
  if (target > 2) {
    try { sheet.getRange(target - 1, 1, 1, lastCol).copyFormatToRange(sheet, 1, lastCol, target, target); } catch (ignoreFmt) { }
  }
  try {
    if (ix["날짜"] !== undefined) sheet.getRange(target, ix["날짜"] + 1).setNumberFormat("yyyy-mm-dd");
  } catch (ignoreFmt2) { }
  if (gAt === undefined) {
    sheet.getRange(target, 1, 1, lastCol).setValues([row]);
  } else {
    /* A:F 만 쓰고 (G열 건너뜀) H:I 를 쓴다 */
    if (gAt > 0) sheet.getRange(target, 1, 1, gAt).setValues([row.slice(0, gAt)]);
    var rightW = lastCol - gAt - 1;
    if (rightW > 0) sheet.getRange(target, gAt + 2, 1, rightW).setValues([row.slice(gAt + 1)]);
    /* 101행을 넘어 미리 깔린 수식이 없는 새 행에만 같은 금액 수식을 넣어 둔다 */
    if (!hasG) {
      var E = colName(ix["수량"]) + target, F = colName(ix["단가"]) + target;
      sheet.getRange(target, gAt + 1).setFormula('=IF(OR(' + E + '="",' + F + '=""),"",' + E + '*' + F + ')');
    }
  }
  flushCache();
  return { ok: true, sheet: def.tab, row: target };
}

/* 기존 행 수정 — 앱이 보낸 열만 바꾸고, 수식 칸(완료 일시·잔금 등)은 건드리지 않는다 */
function updateRow(body) {
  var type = TYPE_ALIAS[body.type] || body.type;
  var def = TYPES[type];
  if (!def) return { ok: false, message: "알 수 없는 type: " + body.type };
  if (def.readOnly) return { ok: false, error: "read_only", message: "읽기 전용 탭입니다: " + def.tab };
  var sheet = tabOf(def);
  if (!sheet) return { ok: false, message: "시트가 없습니다: " + def.tab };

  var row = Math.floor(Number(body.row));
  if (!row || row < 2) return { ok: false, error: "row_not_found", message: "행 번호가 올바르지 않습니다" };
  var lastRow = sheet.getLastRow();
  if (row > lastRow) return { ok: false, error: "row_not_found", message: "시트에 없는 행입니다: " + row };

  var ix = mapOf(sheet, def);
  var lastCol = Math.max(sheet.getLastColumn(), 1);
  var range = sheet.getRange(row, 1, 1, lastCol);
  var vals = range.getValues()[0];
  var disp = range.getDisplayValues()[0];
  var forms = range.getFormulas()[0];

  /* 이 줄이 정말 기록 줄인지 확인 (빈 줄·머리글 줄 보호) */
  var bcols = boundsCols(ix, def);
  var hasContent = false;
  for (var bi = 0; bi < bcols.length; bi++) {
    if (String(disp[bcols[bi]] == null ? "" : disp[bcols[bi]]).trim() !== "") { hasContent = true; break; }
  }
  if (!hasContent) return { ok: false, error: "row_not_found", message: "빈 행은 수정할 수 없습니다" };

  /* 안전 확인 — 앱이 보고 있던 고객명·모델명(업무는 진행업무)이 그대로인지 */
  var expect = body.expect || {};
  for (var ek in expect) {
    if (!expect.hasOwnProperty(ek)) continue;
    var eat = ix[ek];
    if (eat === undefined) continue;
    var cur = String(disp[eat] == null ? "" : disp[eat]).trim();
    var want = String(expect[ek] == null ? "" : expect[ek]).trim();
    if (cur !== want) {
      return { ok: false, error: "row_mismatch", message: "시트 내용이 바뀌어 수정하지 않았습니다 (" + ek + ")" };
    }
  }

  var data = body.data || {};
  var touched = {};
  var updated = 0;

  for (var i = 0; i < def.cols.length; i++) {
    var k = def.cols[i].k;
    if (!data.hasOwnProperty(k)) continue;
    var at = ix[k];
    if (at === undefined) continue;
    if (forms[at]) continue; /* 사장님 수식은 그대로 둔다 */
    if (def.resid && def.resid.k === k) continue; /* 잔액·잔금은 아래에서 수식으로 */
    var v = data[k];
    if (v === undefined || v === null) v = "";
    if (def.date && def.date.indexOf(k) >= 0 && v !== "") v = toDate(v);
    vals[at] = v;
    touched[at] = true;
    updated++;
  }

  /* 잔액·잔금: 수식이 있으면 그대로, 없으면 금액이 바뀐 경우 수식으로 되돌린다 */
  if (def.resid) {
    var atR = ix[def.resid.k];
    if (atR !== undefined && !forms[atR]) {
      if (data.hasOwnProperty(def.resid.k) || data.hasOwnProperty(def.resid.a) || data.hasOwnProperty(def.resid.b)) {
        var A = colName(ix[def.resid.a]) + row, B = colName(ix[def.resid.b]) + row;
        vals[atR] = def.resid.guard ? '=if(' + A + '<>"",' + A + "-" + B + ',"")' : "=" + A + "-" + B;
        touched[atR] = true;
        updated++;
      }
    }
  }

  /* 건드리지 않은 칸의 수식은 원래대로 되돌린다 (읽어 온 계산값으로 덮어쓰지 않게) */
  for (var c = 0; c < lastCol; c++) {
    if (!touched[c] && forms[c]) vals[c] = forms[c];
  }

  if (!updated) return { ok: true, sheet: def.tab, row: row, updated: 0 };
  range.setValues([vals]);
  return { ok: true, sheet: def.tab, row: row, updated: updated };
}

/* v22: 기록 줄 실제 삭제 — 앱이 보고 있던 고객명·모델명(expect)이 그대로일 때만 그 행을 지운다.
   updateRow 와 같은 안전 확인을 쓰고, 확인 항목이 하나도 없으면 지우지 않는다.
   지운 행 아래 기록들의 행 번호는 시트가 알아서 하나씩 당기고, 앱은 응답의 deleted 로 _row 를 보정한다. */
function deleteRow(body) {
  var type = TYPE_ALIAS[body.type] || body.type;
  var def = TYPES[type];
  if (!def) return { ok: false, message: "알 수 없는 type: " + body.type };
  /* v30: consent 는 readOnly 이지만 deletable 이면 삭제만 허용한다 (add·update 는 계속 read_only 로 막힘) */
  if (def.readOnly && !def.deletable) return { ok: false, error: "read_only", message: "읽기 전용 탭입니다: " + def.tab };
  var sheet = tabOf(def);
  if (!sheet) return { ok: false, message: "시트가 없습니다: " + def.tab };

  var row = Math.floor(Number(body.row));
  if (!row || row < 2) return { ok: false, error: "row_not_found", message: "행 번호가 올바르지 않습니다" };
  var lastRow = sheet.getLastRow();
  if (row > lastRow) return { ok: false, error: "row_not_found", message: "시트에 없는 행입니다: " + row };

  var ix = mapOf(sheet, def);
  var lastCol = Math.max(sheet.getLastColumn(), 1);
  var disp = sheet.getRange(row, 1, 1, lastCol).getDisplayValues()[0];

  /* 머리글 줄·빈 줄은 지우지 않는다 */
  var bcols = boundsCols(ix, def);
  var hasContent = false;
  for (var bi = 0; bi < bcols.length; bi++) {
    if (String(disp[bcols[bi]] == null ? "" : disp[bcols[bi]]).trim() !== "") { hasContent = true; break; }
  }
  if (!hasContent) return { ok: false, error: "row_not_found", message: "빈 행은 삭제할 수 없습니다" };

  /* 안전 확인 — 앱이 보고 있던 고객명·모델명(업무는 진행업무)이 그대로인지 */
  var expect = body.expect || {};
  var checked = 0;
  for (var ek in expect) {
    if (!expect.hasOwnProperty(ek)) continue;
    var eat = ix[ek];
    if (eat === undefined) continue;
    checked++;
    var cur = String(disp[eat] == null ? "" : disp[eat]).trim();
    var want = String(expect[ek] == null ? "" : expect[ek]).trim();
    if (cur !== want) {
      return { ok: false, error: "row_mismatch", message: "시트 내용이 바뀌어 삭제하지 않았습니다 (" + ek + ")" };
    }
  }
  if (!checked) return { ok: false, error: "row_mismatch", message: "확인할 값(expect)이 없어 삭제하지 않았습니다" };

  sheet.deleteRow(row);
  return { ok: true, deleted: row, sheet: def.tab };
}

/* 시트를 손으로 고친 경우에도 캐시를 비운다 (간단 트리거 onEdit, 권한 승인 없이 동작) */
function onEdit() {
  flushCache();
}

/* 압축 형식의 {cols, rows} → 옛 형식(행마다 열 이름) */
function legacyRows(got) {
  var list = [];
  if (!got) return list;
  for (var r = 0; r < got.rows.length; r++) {
    var o = {};
    for (var c = 0; c < got.cols.length; c++) o[got.cols[c]] = got.rows[r][c];
    list.push(o);
  }
  return list;
}

/* 예전 형식: 행마다 열 이름을 붙인 객체 배열 */
function readSheet(type) {
  return legacyRows(readSheetCompact(type));
}

/* 압축 형식: { cols:[..., "_row"], rows:[[..., 시트행번호], ...] }
   표 범위를 한 번에 읽어 메모리에서 실제 내용이 있는 마지막 줄을 가림 →
   아래쪽에 깔린 빈 서식 줄(날짜·구분 기본값만 있는 줄)은 넣지 않는다.
   maxRows > 0 이면 마지막 maxRows 행만 남긴다(action=boot/recent 의 빠른 읽기). */
function readCompact(type, maxRows, noCache) {
  var def = TYPES[type];
  var empty = { cols: [], rows: [] };
  if (!def) return empty;
  var sheet = tabOf(def);
  if (!sheet) return empty;

  var ix = mapOf(sheet, def, noCache);
  var cols = [], take = [];
  for (var i = 0; i < def.cols.length; i++) {
    var k = def.cols[i].k;
    cols.push(k);
    take.push(ix[k]); /* 없으면 undefined → 빈 값 */
  }
  var colsOut = cols.concat(["_row"]);
  var width = 0;
  for (var t = 0; t < take.length; t++) {
    if (take[t] !== undefined && take[t] + 1 > width) width = take[t] + 1;
  }
  var lastRow = sheet.getLastRow();
  if (!width || lastRow < 2) return { cols: colsOut, rows: [] };

  /* 표시값을 그대로 읽는다 → 셀마다 Date 변환(formatDate)을 하지 않아 훨씬 빠르다 */
  var values = sheet.getRange(2, 1, lastRow - 1, width).getDisplayValues();

  var needAt = (def.need || []).map(function (k) { return ix[k]; });
  var boundAt = boundsCols(ix, def);

  /* 실제 내용이 있는 마지막 줄 찾기 */
  var lastIdx = -1;
  for (var r = values.length - 1; r >= 0; r--) {
    var src = values[r];
    for (var b = 0; b < boundAt.length; b++) {
      if (String(src[boundAt[b]] == null ? "" : src[boundAt[b]]).trim() !== "") { lastIdx = r; break; }
    }
    if (lastIdx >= 0) break;
  }
  if (lastIdx < 0) return { cols: colsOut, rows: [] };

  var from = maxRows > 0 ? Math.max(0, lastIdx - maxRows + 1) : 0;
  var rows = [];
  for (var r2 = from; r2 <= lastIdx; r2++) {
    var src2 = values[r2];
    var skip = false;
    for (var n = 0; n < needAt.length; n++) {
      if (needAt[n] === undefined) continue;
      if (String(src2[needAt[n]] || "").trim() === "") { skip = true; break; }
    }
    if (skip) continue;

    /* 실제 내용이 있는 줄만 (날짜·구분 기본값만 깔린 빈 줄 제외) */
    var content = false;
    for (var b2 = 0; b2 < boundAt.length; b2++) {
      if (String(src2[boundAt[b2]] == null ? "" : src2[boundAt[b2]]).trim() !== "") { content = true; break; }
    }
    if (!content) continue;

    var row = [], blank = true;
    for (var k2 = 0; k2 < cols.length; k2++) {
      var v = cellVal(def, src2, take[k2], cols[k2]);
      if (v !== "" && v !== 0) blank = false;
      row.push(v);
    }
    if (blank) continue;

    /* 총재고 열이 시트에 없으면 위치별 합계로 채운다 */
    if (def.sum && ix[def.sum.k] === undefined) {
      var pos = cols.indexOf(def.sum.k), total = 0;
      for (var s = 0; s < def.sum.parts.length; s++) total += Number(row[cols.indexOf(def.sum.parts[s])]) || 0;
      if (pos >= 0) row[pos] = total;
    }
    row.push(r2 + 2); /* _row: 시트의 1-based 행 번호 */
    rows.push(row);
  }
  return { cols: colsOut, rows: rows };
}

function readSheetCompact(type) {
  return readCompact(type, 0);
}

/* 마지막 maxRows 행만 읽는다 (action=recent 용) — 전체를 읽지 않고
   keyCols 첫 열을 한 번 훑어 마지막 기록 줄을 찾은 뒤 그 근처만 읽는다. */
function readTailCompact(type, maxRows, noCache) {
  var def = TYPES[type];
  var empty = { cols: [], rows: [] };
  if (!def) return empty;
  var sheet = tabOf(def);
  if (!sheet) return empty;
  var ix = mapOf(sheet, def, noCache);
  var cols = [], take = [];
  for (var i = 0; i < def.cols.length; i++) {
    var k = def.cols[i].k;
    cols.push(k);
    take.push(ix[k]);
  }
  var colsOut = cols.concat(["_row"]);
  var width = 0;
  for (var t = 0; t < take.length; t++) {
    if (take[t] !== undefined && take[t] + 1 > width) width = take[t] + 1;
  }
  var lastRow = sheet.getLastRow();
  if (!width || lastRow < 2) return { cols: colsOut, rows: [] };

  /* 작은 탭(업무 등)은 통째로 읽는 편이 적은 호출로 끝난다 */
  if (lastRow - 1 <= maxRows + 50) return readCompact(type, maxRows, noCache);

  /* keyCols 첫 열 한 번 훑어 마지막 기록 줄 찾기 */
  var probeKey = (def.keyCols && def.keyCols.length) ? def.keyCols[0] : def.cols[0].k;
  var pat = ix[probeKey];
  var top = 1;
  if (pat !== undefined) {
    var pv = sheet.getRange(2, pat + 1, lastRow - 1, 1).getDisplayValues();
    for (var r = pv.length - 1; r >= 0; r--) {
      if (String(pv[r][0] == null ? "" : pv[r][0]).trim() !== "") { top = r + 2; break; }
    }
  }
  if (top < 2) return readCompact(type, maxRows, noCache); /* 마지막 줄을 못 찾으면 전체로 */
  var start = Math.max(2, top - maxRows + 1);
  var values = sheet.getRange(start, 1, top - start + 1, width).getDisplayValues();
  return buildCompactRows(values, start, def, ix, cols, take);
}

/* v29: 정비동의서 가벼운 꼬리 읽기 — CacheService 를 전혀 쓰지 않는다.
   시트 맨 아래 (maxRows + 60) 행만 한 번에 읽어, 내용 있는 마지막 줄부터 최대 maxRows 행만 돌려준다.
   아래쪽이 빈 서식 줄로 길게 비어 있어 한 창 안에 내용이 없으면 기존 꼬리 찾기(readTailCompact)로 되돌아간다. */
function readConsentTail(maxRows) {
  var def = TYPES.consent;
  var empty = { cols: [], rows: [] };
  var sheet = tabOf(def);
  if (!sheet) return empty;
  var ix = mapOf(sheet, def, true);
  var cols = [], take = [];
  for (var i = 0; i < def.cols.length; i++) { cols.push(def.cols[i].k); take.push(ix[def.cols[i].k]); }
  var colsOut = cols.concat(["_row"]);
  var width = 0;
  for (var t = 0; t < take.length; t++) if (take[t] !== undefined && take[t] + 1 > width) width = take[t] + 1;
  var lastRow = sheet.getLastRow();
  if (!width || lastRow < 2) return { cols: colsOut, rows: [] };
  var want = Math.max(Math.floor(Number(maxRows)) || 0, 1);
  var span = Math.min(lastRow - 1, want + 60);
  var start = lastRow - span + 1;
  var values = sheet.getRange(start, 1, span, width).getDisplayValues();
  var got = buildCompactRows(values, start, def, ix, cols, take, 0);
  if (!got.rows.length && start > 2) return readTailCompact("consent", want, true);
  if (got.rows.length > want) got.rows = got.rows.slice(got.rows.length - want);
  return got;
}

/* start 행부터 읽어 온 표시값 배열을 압축 행들로 만든다 */
function buildCompactRows(values, start, def, ix, cols, take, limit) {
  var colsOut = cols.concat(["_row"]);
  var needAt = (def.need || []).map(function (k) { return ix[k]; });
  var boundAt = boundsCols(ix, def);
  var rows = [];
  for (var r = 0; r < values.length; r++) {
    if (limit > 0 && rows.length >= limit) break;
    var src = values[r];
    var skip = false;
    for (var n = 0; n < needAt.length; n++) {
      if (needAt[n] === undefined) continue;
      if (String(src[needAt[n]] || "").trim() === "") { skip = true; break; }
    }
    if (skip) continue;
    var content = false;
    for (var b = 0; b < boundAt.length; b++) {
      if (String(src[boundAt[b]] == null ? "" : src[boundAt[b]]).trim() !== "") { content = true; break; }
    }
    if (!content) continue;
    var row = [], blank = true;
    for (var k = 0; k < cols.length; k++) {
      var v = cellVal(def, src, take[k], cols[k]);
      if (v !== "" && v !== 0) blank = false;
      row.push(v);
    }
    if (blank) continue;
    if (def.sum && ix[def.sum.k] === undefined) {
      var pos = cols.indexOf(def.sum.k), total = 0;
      for (var s = 0; s < def.sum.parts.length; s++) total += Number(row[cols.indexOf(def.sum.parts[s])]) || 0;
      if (pos >= 0) row[pos] = total;
    }
    row.push(start + r);
    rows.push(row);
  }
  return { cols: colsOut, rows: rows };
}

/* ---------------------------------------------------------- 탭·열 찾기 */
function normHeader(v) {
  return String(v == null ? "" : v).replace(/[\s\u00a0"'`]/g, "");
}

/* 탭 이름으로 시트를 찾는다. 띄어쓰기·대소문자가 조금 달라도 찾는다. */
function tabOf(def) {
  var ss = book();
  /* v34: def.tab 을 먼저, 없으면 fallbacks(예: 클린쳐타이어 → 옛 타이어재고) 도 찾아본다 */
  var names = [def.tab].concat(def.fallbacks || []);
  for (var n = 0; n < names.length; n++) {
    var byName = ss.getSheetByName(names[n]);
    if (byName) return byName;
    var want = normHeader(names[n]);
    var sheets = ss.getSheets();
    for (var i = 0; i < sheets.length; i++) {
      if (normHeader(sheets[i].getName()) === want) return sheets[i];
    }
  }
  return null;
}

/* 앱 열 이름 → 시트 열 번호(0부터). 한 실행 안에서는 MAP_CACHE,
   실행이 바뀌어도 헤더를 매번 읽지 않도록 CacheService 에도 작게 담아 둔다. */
var MAP_CACHE = {};
function mapOf(sheet, def, noCache) {
  var key = sheet.getSheetId() + "|" + def.tab;
  if (MAP_CACHE[key]) return MAP_CACHE[key];
  /* v29: noCache 이면 CacheService 를 읽지도 쓰지도 않는다 (정비동의서 가벼운 확인 경로) */
  var cache = noCache ? null : scriptCache();
  var cbase = cacheBase("map:" + def.tab);
  var hit = cache ? cacheGetJSON(cache, cbase) : null;
  if (hit) { MAP_CACHE[key] = hit; return hit; }

  var last = Math.max(sheet.getLastColumn(), 1);
  var raw = sheet.getRange(1, 1, 1, last).getValues()[0];
  var heads = raw.map(normHeader);

  var ix = {};
  for (var i = 0; i < def.cols.length; i++) {
    var c = def.cols[i];
    var found = undefined; /* 매 열마다 반드시 초기화 — var found; 만 쓰면 앞 열의 결과가 남는다 */
    for (var a = 0; a < c.h.length; a++) {
      var want = normHeader(c.h[a]);
      for (var col = 0; col < heads.length; col++) {
        if (heads[col] === want) { found = col; break; }
      }
      if (found !== undefined) break;
    }
    /* 헤더 글자가 비어 있는 열(예: 재고관리표 A열)은 위치로 잡는다 */
    if (found === undefined && c.pos !== undefined && (heads[c.pos] === "" || heads[c.pos] === undefined)) {
      found = c.pos;
    }
    if (found !== undefined) ix[c.k] = found;
  }
  MAP_CACHE[key] = ix;
  if (cache) cachePutJSON(cache, cbase, ix);
  return ix;
}

/* 실제 기록 줄을 가리는 열들 (0부터). def.bounds 가 없으면 매핑된 전체 열 */
function boundsCols(ix, def) {
  var keys = (def.bounds && def.bounds.length) ? def.bounds : null;
  var out = [];
  if (keys) {
    for (var i = 0; i < keys.length; i++) {
      var at = ix[keys[i]];
      if (at !== undefined && out.indexOf(at) < 0) out.push(at);
    }
  }
  if (!out.length) {
    for (var j = 0; j < def.cols.length; j++) {
      var a = ix[def.cols[j].k];
      if (a !== undefined && out.indexOf(a) < 0) out.push(a);
    }
  }
  return out;
}

/* 표의 실제 마지막 기록 줄 (1-based).
   getLastRow() 는 표 밖에 남은 메모·ID(예: 자전거판매 현황표 Z1155)나 아래쪽에 깔린 수식·기본값 때문에
   엉뚱하게 큰 값을 주므로, 먼저 keyCols 열들을 한 열씩 훑어 마지막 내용 줄을 찾는다. */
function findTableLastRow(sheet, ix, def) {
  var lastRow = sheet.getLastRow();
  if (lastRow < 2) return 1;
  var b = boundsCols(ix, def);
  if (!b.length) return lastRow;

  var probes = [];
  var pk = def.keyCols || [];
  for (var k = 0; k < pk.length; k++) {
    var at = ix[pk[k]];
    if (at !== undefined && b.indexOf(at) >= 0 && probes.indexOf(at) < 0) probes.push(at);
  }
  if (!probes.length) probes = b.slice(0, 2);
  probes = probes.slice(0, 2);

  var top = 1;
  for (var p = 0; p < probes.length; p++) {
    var col = probes[p];
    var vals = sheet.getRange(2, col + 1, lastRow - 1, 1).getDisplayValues();
    for (var r = vals.length - 1; r >= 0; r--) {
      if (String(vals[r][0] == null ? "" : vals[r][0]).trim() !== "") {
        if (r + 2 > top) top = r + 2;
        break;
      }
    }
  }
  /* 훑은 열이 비어 있는 줄이 바로 아래에 남아 있을 수 있어 40줄까지는 다른 열도 확인 */
  if (top >= 2) {
    var checkTo = Math.min(lastRow, top + 40);
    if (checkTo > top) {
      var others = b.filter(function (c) { return probes.indexOf(c) < 0; });
      if (others.length) {
        var min = Math.min.apply(null, others), max = Math.max.apply(null, others);
        var tail = sheet.getRange(top + 1, min + 1, checkTo - top, max - min + 1).getDisplayValues();
        for (var i = tail.length - 1; i >= 0; i--) {
          for (var j = 0; j < others.length; j++) {
            if (String(tail[i][others[j] - min] == null ? "" : tail[i][others[j] - min]).trim() !== "") {
              return top + 1 + i;
            }
          }
        }
      }
    }
    return top;
  }

  /* keyCols 로는 못 찾았으면 예전처럼 getLastRow 기준으로 되돌린다 */
  return lastRow;
}

/* 앱이 쓸 줄 번호 — 표의 실제 마지막 줄 + 1 */
function nextRow(sheet, ix, def) {
  var last = findTableLastRow(sheet, ix, def);
  if (!last || last < 1) last = 1;
  return last + 1;
}

/* v37: 맨 아래 빈 여분 행 버퍼 — 새 줄을 쓰기 전에 시트 끝(getMaxRows) 아래로 빈 행을 minBuffer(50)줄 늘린다.
   · sheet.getMaxRows() - targetRow < minBuffer 일 때만 sheet.insertRowsAfter(sheet.getMaxRows(), minBuffer).
   · 기존 데이터·수식·서식·셀 값은 절대 건드리지 않고, 시트 맨 아래 빈 여분 행만 늘린다.
   · 시트 최대 행 한도 등으로 늘리지 못해도 기록은 그대로 진행하도록 try/catch 로 감싼다.
   돌려주는 값: 이번에 늘린 줄 수(늘리지 않았거나 실패하면 0). */
function ensureBufferRows_(sheet, targetRow, minBuffer) {
  if (!sheet) return 0;
  var want = Math.floor(Number(minBuffer) || ROW_BUFFER_MIN);
  if (!(want > 0)) return 0;
  try {
    var maxRows = sheet.getMaxRows();
    var need = Math.floor(Number(targetRow) || 0);
    if (maxRows - need >= want) return 0;
    sheet.insertRowsAfter(maxRows, want);
    return want;
  } catch (e) {
    return 0;
  }
}

/* 잔액·잔금 수식 */
function applyResid(row, ix, spec, target) {
  var at = ix[spec.k], a = ix[spec.a], b = ix[spec.b];
  if (at === undefined || a === undefined || b === undefined) return;
  var A = colName(a) + target, B = colName(b) + target;
  row[at] = spec.guard
    ? '=if(' + A + '<>"",' + A + "-" + B + ',"")'
    : "=" + A + "-" + B;
}

/* 0 → A, 26 → AA */
function colName(i) {
  var s = "";
  i = Number(i) + 1;
  while (i > 0) {
    var m = (i - 1) % 26;
    s = String.fromCharCode(65 + m) + s;
    i = Math.floor((i - 1) / 26);
  }
  return s;
}

/* 'yyyy-MM-dd' → 시트 날짜 셀에 들어갈 Date (그 시트의 시간대 기준 0시) */
function toDate(v) {
  var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(v));
  if (!m) return v;
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
}

/* ---------------------------------------------------------- 캐시 */
/* CacheService 는 키 하나에 100KB 까지만 담을 수 있다.
   전체 응답(약 380KB)은 gzip → base64 로 줄인 뒤 90,000자 이하 조각(chunk)으로 나눠 담고,
   조각 수는 <base>:m 에 적는다. 읽기는 getAll 로 한 번에 가져온다. */
function scriptCache() {
  try { return CacheService.getScriptCache(); } catch (ignore) { return null; }
}
function tokenTag() {
  try {
    var d = Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, String(TOKEN || ""));
    var s = "";
    for (var i = 0; i < 6; i++) s += ("0" + (d[i] & 0xff).toString(16)).slice(-2);
    return s;
  } catch (ignore) { return "x"; }
}
function cacheBase(tag) {
  return CACHE_VER + ":" + tokenTag() + ":" + tag;
}
function cacheGetJSON(cache, base) {
  if (!cache) return null;
  try {
    var metaRaw = cache.get(base + ":m");
    if (!metaRaw) return null;
    var meta = JSON.parse(metaRaw);
    var n = Number(meta && meta.n) || 0;
    if (n < 1) return null;
    var keys = [];
    for (var i = 0; i < n; i++) keys.push(base + ":" + i);
    var map = cache.getAll(keys);
    var txt = "";
    for (var j = 0; j < n; j++) {
      var part = map[keys[j]];
      if (part === undefined || part === null) return null;
      txt += part;
    }
    if (meta.gz) {
      var blob = Utilities.ungzip(Utilities.newBlob(Utilities.base64Decode(txt), "application/octet-stream", "c.gz"));
      txt = blob.getDataAsString();
    }
    return JSON.parse(txt);
  } catch (ignore) {
    return null;
  }
}
function packJSON(obj) {
  var txt = JSON.stringify(obj);
  try {
    var gz = Utilities.gzip(Utilities.newBlob(txt, "text/plain", "c.json"));
    return { gz: true, txt: Utilities.base64Encode(gz.getBytes()) };
  } catch (ignore) {
    return { gz: false, txt: txt };
  }
}
function cachePutJSON(cache, base, obj) {
  if (!cache) return;
  try {
    var packed = packJSON(obj);
    var txt = packed.txt;
    var n = Math.ceil(txt.length / CACHE_CHUNK) || 1;
    if (n > CACHE_SLOTS) return; /* 너무 크면 캐시를 건너뛴다 */
    var map = {};
    var pos = 0;
    for (var i = 0; i < n; i++) {
      var end = Math.min(txt.length, pos + CACHE_CHUNK);
      /* 서로게이트 쌍(이모지 등) 중간을 자르지 않는다 */
      if (end < txt.length) {
        var ch = txt.charCodeAt(end - 1);
        if (ch >= 0xD800 && ch <= 0xDBFF) end--;
      }
      map[base + ":" + i] = txt.slice(pos, end);
      pos = end;
    }
    cache.putAll(map, CACHE_SEC);
    cache.put(base + ":m", JSON.stringify({ n: n, gz: packed.gz, len: txt.length }), CACHE_SEC);
  } catch (ignore) { }
}
function flushCache() {
  var cache = scriptCache();
  if (!cache) return;
  var keys = [];
  ["all", "fast"].forEach(function (tag) {
    var base = cacheBase(tag);
    keys.push(base + ":m");
    for (var i = 0; i < CACHE_SLOTS; i++) keys.push(base + ":" + i);
  });
  /* 예전 키(ymops6)도 함께 지운다 */
  Object.keys(TYPES).forEach(function (k) {
    keys.push("ymops6:" + tokenTag() + ":" + k + ":c");
    keys.push("ymops6:" + tokenTag() + ":" + k + ":f");
  });
  try { cache.removeAll(keys); } catch (ignore) { }
}

/* 전체 4개 탭 (조각 캐시) */
function getAllCompact(fresh) {
  var cache = scriptCache();
  var base = cacheBase("all");
  if (!fresh) {
    var hit = cacheGetJSON(cache, base);
    if (hit) return hit;
  }
  var data = {
    repair: readSheetCompact("repair"),
    sales: readSheetCompact("sales"),
    inventory: readSheetCompact("inventory"),
    tasks: readSheetCompact("tasks"),
    consent: readSheetCompact("consent"),
    tires: readSheetCompact("tire") /* v31: 타이어재고 → v34 클린쳐타이어 */,
    foldTires: readSheetCompact("foldtire") /* v34: 폴드타이어 */,
    shoes: readSheetCompact("shoes") /* v35: 슈즈 */
  };
  cachePutJSON(cache, base, data);
  /* 전체를 새로 읽을 때는 빠른 반영 캐시(fast)도 같이 맞춰 둔다
     (시트에서 행을 지운 뒤 onEdit 이 안 돌아도 full 동기화 한 번이면 boot/recent 도 최신) */
  cachePutJSON(cache, cacheBase("fast"), {
    repair: sliceTail(data.repair, RECENT_REPAIR),
    sales: sliceTail(data.sales, RECENT_SALES),
    tasks: data.tasks,
    consent: sliceTail(data.consent, RECENT_CONSENT),
    tires: data.tires /* v31 */,
    foldTires: data.foldTires /* v34 */,
    shoes: data.shoes /* v35 */
  });
  return data;
}

/* 빠른 반영용 한 벌 — 최근 정비 80행 + 최근 판매 50행 + 업무 전체 (조각 캐시).
   boot 와 recent 가 같은 캐시를 써서, 둘 중 하나만 받아도 다음 요청이 바로 캐시 적중한다. */
function getFastCompact(fresh) {
  var cache = scriptCache();
  var base = cacheBase("fast");
  if (!fresh) {
    var hit = cacheGetJSON(cache, base);
    if (hit) return hit;
  }
  var data = {
    /* v20: 정비·판매는 오름차순(옛날 → 최신)이라 맨 아래(최신)에서 readTailCompact 로 읽는다. 업무·동의서도 꼬리에서 */
    repair: readTailCompact("repair", RECENT_REPAIR),
    sales: readTailCompact("sales", RECENT_SALES),
    tasks: readSheetCompact("tasks"),
    consent: sliceTail(readTailCompact("consent", RECENT_CONSENT + 10), RECENT_CONSENT),
    tires: readSheetCompact("tire") /* v31: 클린쳐타이어 — 규격 수가 적어 통째로 */,
    foldTires: readSheetCompact("foldtire") /* v34: 폴드타이어 — 실사 33줄이라 통째로 */,
    shoes: readSheetCompact("shoes") /* v35: 슈즈 — 실사 93줄이라 통째로 */
  };
  cachePutJSON(cache, base, data);
  return data;
}
function sliceTail(got, n) {
  if (!got || !got.rows || got.rows.length <= n) return got;
  return { cols: got.cols, rows: got.rows.slice(got.rows.length - n) };
}
function getBootCompact(fresh) {
  var fast = getFastCompact(fresh);
  return {
    repair: sliceTail(fast.repair, BOOT_REPAIR),
    sales: sliceTail(fast.sales, BOOT_SALES),
    /* 최근 업무 30건 — 진행 중인 업무가 표 아래쪽에 있어 꼬리 30건이면 충분하다 */
    tasks: sliceTail(fast.tasks, BOOT_TASKS),
    /* 최근 동의서 25건만 — 앱 시작 속도를 지키면서 방금 QR 접수된 동의서를 바로 보여 준다 */
    consent: sliceTail(fast.consent, BOOT_CONSENT),
    /* v31: 타이어 재고는 규격 수가 적어 boot 에 함께 내려준다 (v34: 폴드타이어도) */
    tires: fast.tires,
    foldTires: fast.foldTires,
    shoes: fast.shoes /* v35: 슈즈 */
    /* v17: 출퇴근은 앱 기기에만 저장하므로 boot/recent/all 어디에도 넣지 않는다 */
  };
}
function getRecentCompact(fresh) {
  return getFastCompact(fresh);
}

/* ---------------------------------------------------------- 재고 위치 맞추기 */
/* 이 재고 행이 요청한 상품(모델·색상·사이즈)이 맞는지 */
function stockRowMatches(dataRow, ix, body) {
  var model = String(dataRow[ix["모델명"]] || "").trim();
  if (model !== String(body.model || "").trim()) return false;
  if (body.color && ix["색상"] !== undefined && String(dataRow[ix["색상"]] || "").trim() !== String(body.color).trim()) return false;
  if (body.size && ix["사이즈"] !== undefined && !sameNum(dataRow[ix["사이즈"]], body.size)) return false;
  return true;
}
/* 층별 수량 칸의 숫자 읽기 — 앱(K.num)과 똑같이 숫자만 뽑아 읽는다.
   시트에 "1걸" · "2(연식보기)" · "`1" 처럼 수량 뒤에 메모가 붙은 칸이 있어 Number() 로는 0 이 되어
   앱이 보고 있는 값(base)과 어긋나기 때문이다. (예: "1걸" → 1) */
function stockNum(v) {
  if (typeof v === "number") return isFinite(v) ? Math.round(v) : 0;
  var d = String(v == null ? "" : v).replace(/[^\d]/g, "");
  return d ? parseInt(d, 10) : 0;
}
/* 이 재고 행의 층별 현재 수량 (빈 칸·글자 → 0, "1걸" → 1) */
function stockLocsOf(dataRow, ix, def) {
  var o = {};
  for (var i = 0; i < def.sum.parts.length; i++) {
    var loc = def.sum.parts[i];
    var at = ix[loc];
    if (at !== undefined) o[loc] = stockNum(dataRow[at]);
  }
  return o;
}
/* v24: action:"stock" — 정확히 그 재고 행에만 쓴다.
   body = { model, color, size, row(시트 행 번호·선택), base(앱이 보고 있던 층별 수량·선택), locations:{층:수량} }
   돌려주는 값: { updated: 1|0, row: 시트 행 번호, current: 쓴 뒤의 층별 수량, error: "..", message: ".." }
     error "row_mismatch"  = row 번호 자리의 행이 이 상품이 아니다 (시트 행이 밀렸다)
     error "ambiguous_row" = row 없이 이름으로만 찾았는데 같은 상품 행이 여러 개다
     error "row_not_found" = 찾는 상품 행이 없다
     error "stock_conflict"= base 로 보낸 값과 시트 현재 값이 다르다 → 쓰지 않았다 (current 에 시트 현재 값) */
function setStock(body) {
  var def = TYPES.inventory;
  var sheet = tabOf(def);
  if (!sheet) throw new Error("재고 탭이 없습니다: " + def.tab);

  var ix = mapOf(sheet, def);
  if (ix["모델명"] === undefined) throw new Error("모델 열이 없습니다: " + def.tab);

  var last = findTableLastRow(sheet, ix, def);
  var width = 0;
  for (var c = 0; c < def.cols.length; c++) {
    var at0 = ix[def.cols[c].k];
    if (at0 !== undefined && at0 + 1 > width) width = at0 + 1;
  }
  if (last < 2 || !width) return { updated: 0, error: "row_not_found", message: "재고 표가 비어 있습니다" };
  var data = sheet.getRange(2, 1, last - 1, width).getValues();
  var locs = body.locations || {};

  var hit = -1; /* data 안의 0부터 시작하는 행 위치 */
  var wantRow = Math.floor(Number(body.row)) || 0;
  if (body.row !== undefined && body.row !== null && body.row !== "" && wantRow >= 2) {
    /* 앱이 시트 행 번호를 보냈다 → 그 행이 정말 이 상품일 때만 쓴다 (다른 행은 건드리지 않는다) */
    if (wantRow - 2 >= data.length || !stockRowMatches(data[wantRow - 2], ix, body)) {
      return { updated: 0, row: wantRow, error: "row_mismatch", message: "시트 " + wantRow + "행이 이 상품이 아닙니다 (시트 행이 바뀌었습니다)" };
    }
    hit = wantRow - 2;
  } else {
    var found = [];
    for (var r = 0; r < data.length; r++) {
      if (stockRowMatches(data[r], ix, body)) found.push(r);
    }
    if (!found.length) return { updated: 0, error: "row_not_found", message: "재고 시트에서 해당 상품 행을 찾지 못했습니다" };
    if (found.length > 1) return { updated: 0, error: "ambiguous_row", message: "같은 모델·색상·사이즈의 재고 행이 " + found.length + "개라 어느 행인지 정할 수 없습니다" };
    hit = found[0];
  }

  var cur = stockLocsOf(data[hit], ix, def);
  /* v24: 앱이 보고 있던 값(base)과 시트 현재 값이 다르면 덮어쓰지 않는다 —
     시트에서 직접 고쳤거나 다른 기기가 먼저 바꾼 것이라, 낡은 앱 값으로 시트를 망가뜨리지 않기 위해서다. */
  if (body.base && typeof body.base === "object") {
    var differ = false;
    for (var bi = 0; bi < def.sum.parts.length; bi++) {
      var bl = def.sum.parts[bi];
      if (cur[bl] === undefined) continue;
      var raw = body.base[bl];
      var bn = (raw === undefined || raw === null || raw === "") ? 0 : (Number(raw) || 0);
      if (bn !== cur[bl]) { differ = true; break; }
    }
    if (differ) return { updated: 0, row: hit + 2, error: "stock_conflict", message: "시트의 재고가 이미 바뀌어 있습니다", current: cur };
  }

  var total = 0;
  for (var i = 0; i < def.sum.parts.length; i++) {
    var loc = def.sum.parts[i];
    var at = ix[loc];
    if (at === undefined) continue;
    var next = locs[loc] !== undefined ? Number(locs[loc]) || 0 : cur[loc];
    if (locs[loc] !== undefined) sheet.getRange(hit + 2, at + 1).setValue(next);
    total += next;
  }
  var totAt = ix["총재고"];
  if (totAt !== undefined) sheet.getRange(hit + 2, totAt + 1).setValue(total);
  var after = {};
  for (var ai = 0; ai < def.sum.parts.length; ai++) {
    var al = def.sum.parts[ai];
    if (cur[al] === undefined) continue;
    after[al] = locs[al] !== undefined ? (Number(locs[al]) || 0) : cur[al];
  }
  return { updated: 1, row: hit + 2, current: after };
}

/* ---------------------------------------------------------- v25: 상품 추가 · 정보 수정
   재고관리표 ver2 의 열 구성(헤더)이 바뀌어도 mapOf 가 찾은 열 번호(ix)로만 쓰기 때문에 그대로 동작한다. */
/* 상품 정보로 고칠 수 있는 열 — 수량(1층·복층·2층조립·4층박스)은 action:"stock" 으로만 만진다 */
var STOCK_EDIT_KEYS = ["카테고리", "제조사", "연식", "모델명", "색상", "사이즈", "권장소비자가격", "프레임", "변속", "브레이크", "무게", "권장키", "비고", "관련링크"];
var STOCK_QTY_KEYS = ["1층", "복층", "2층조립", "4층박스"];

/* 상품 정보 칸에 쓸 값 — 소비자가는 숫자(원)로, 연식은 숫자로만 된 값이면 숫자로, 나머지는 앞뒤 공백을 뗀 글자 */
function stockCellValue(k, v) {
  var s = String(v == null ? "" : v).trim();
  if (k === "권장소비자가격") {
    var d = s.replace(/[^\d]/g, "");
    return d ? Number(d) : "";
  }
  if (k === "연식") {
    if (/^\d+(\.\d+)?$/.test(s)) return Number(s);
    return s;
  }
  return s;
}

/* 새 상품 줄에 쓴 초기 재고를 '재고이력' 에 남길 줄들 — 수량이 있는 층만 */
function stockAddLogs(rec, staff) {
  var out = [];
  if (!rec) return out;
  var when = Utilities.formatDate(new Date(), "Asia/Seoul", "yyyy-MM-dd HH:mm:ss");
  for (var i = 0; i < STOCK_QTY_KEYS.length; i++) {
    var loc = STOCK_QTY_KEYS[i];
    var q = Math.max(0, Number(rec[loc]) || 0);
    if (q <= 0) continue;
    out.push({
      일시: when, 모델명: rec["모델명"] || "", 색상: rec["색상"] || "", 사이즈: rec["사이즈"] || "",
      수입사: rec["제조사"] || "", 위치: loc, 변경전: 0, 변경후: q, 차이: "+" + q,
      담당자: String(staff || ""), 비고: "상품 추가"
    });
  }
  return out;
}

/* v26: 재고 표의 데이터 확인(드롭다운) 목록 — '카테고리'·'제조사' 처럼 목록에서만 고를 수 있는 열.
   시트 2행의 DataValidation(VALUE_IN_LIST)을 읽어 CacheService 에 잠시 담아 둔다. */
function dataValidationList(dv) {
  try {
    var type = String(dv.getCriteriaType());
    if (type.indexOf("VALUE_IN_LIST") < 0) return null;
    var vals = dv.getCriteriaValues();
    if (!vals || !vals.length) return null;
    var first = vals[0], raw = null;
    if (Object.prototype.toString.call(first) === "[object Array]") raw = first;
    else if (first && typeof first.getValues === "function") {
      var got = first.getValues();
      raw = [];
      for (var i = 0; i < got.length; i++) raw.push(got[i][0]);
    }
    if (!raw) return null;
    var out = [];
    for (var j = 0; j < raw.length; j++) {
      var s = String(raw[j] == null ? "" : raw[j]).trim();
      if (s !== "" && out.indexOf(s) < 0) out.push(s);
    }
    return out;
  } catch (e) { return null; }
}
function getStockRules() {
  var cache = scriptCache();
  var base = cacheBase("rules:inventory");
  var hit = cacheGetJSON(cache, base);
  if (hit) return hit;
  var out = { lists: {} };
  try {
    var def = TYPES.inventory;
    var sheet = tabOf(def);
    if (sheet) {
      var ix = mapOf(sheet, def);
      var lastCol = Math.max(sheet.getLastColumn(), 1);
      var rowAt = sheet.getLastRow() >= 2 ? 2 : 1;
      var dvs = sheet.getRange(rowAt, 1, 1, lastCol).getDataValidations()[0];
      for (var i = 0; i < def.cols.length; i++) {
        var k = def.cols[i].k;
        var at = ix[k];
        if (at === undefined) continue;
        var dv = dvs[at];
        if (!dv) continue;
        var list = dataValidationList(dv);
        if (list && list.length) out.lists[k] = list;
      }
    }
  } catch (ignore) { }
  cachePutJSON(cache, base, out);
  return out;
}
/* 목록이 있는 열에 목록 밖의 값이면 그 목록을 돌려준다(괜잡으면 null) */
function stockRuleViolate(k, v) {
  var sv = String(v == null ? "" : v).trim();
  if (!sv) return null; /* 빈 칸은 허용 */
  var lists = getStockRules().lists || {};
  var list = lists[k];
  if (!list || !list.length) return null;
  for (var i = 0; i < list.length; i++) if (String(list[i]).trim() === sv) return null;
  return list;
}

/* v25: action:"stock_add" — 새 상품을 '재고관리표 ver2' 표의 실제 마지막 기록 줄 바로 아래에 한 줄 추가한다.
   body = { record:{ 카테고리, 제조사, 연식, 모델명, 색상, 사이즈, 1층, 복층, 2층조립, 4층박스,
                     권장소비자가격, 프레임, 변속, 브레이크, 무게, 권장키, 비고, 관련링크 } }
   그 줄에 원래 들어 있던 값(체크박스 위치확인·가격표의 FALSE 등)과 수식은 그대로 두고,
   이번에 정하는 칸만 덮어쓴다 — 미리 깔린 서식·체크박스·드롭다운이 망가지지 않게.
   돌려주는 값: { ok:true, row: 새 시트 행 번호, sheet, record: 쓴 값들 } */
function addStock(body) {
  var def = TYPES.inventory;
  var sheet = tabOf(def);
  if (!sheet) return { ok: false, message: "재고 탭이 없습니다: " + def.tab };
  var ix = mapOf(sheet, def);
  if (ix["모델명"] === undefined) return { ok: false, message: "모델 열이 없습니다: " + def.tab };

  var src = body.record || {};
  var model = String(src["모델명"] == null ? "" : src["모델명"]).trim();
  if (!model) return { ok: false, error: "missing_model", message: "모델명을 적어 주세요" };

  var target = nextRow(sheet, ix, def);
  target = Math.max(target || 0, 2);
  ensureBufferRows_(sheet, target, ROW_BUFFER_MIN); /* v37: 빈 여분 행 +50줄 버퍼 */
  var lastCol = Math.max(sheet.getLastColumn(), 1);

  var range = sheet.getRange(target, 1, 1, lastCol);
  var vals = range.getValues()[0];
  var forms = range.getFormulas()[0];
  /* 바로 위 기록 줄의 서식(금액 ₩ 표시 등)을 복사 */
  if (target > 2) {
    try { sheet.getRange(target - 1, 1, 1, lastCol).copyFormatToRange(sheet, 1, lastCol, target, target); } catch (ignoreFmt) { }
  }

  var written = {};
  for (var i = 0; i < def.cols.length; i++) {
    var k = def.cols[i].k;
    if (k === "총재고") continue; /* 시트에 없는 합계 열 */
    var at = ix[k];
    if (at === undefined) continue;
    if (forms[at]) continue; /* 사장님 수식은 그대로 */
    var has = Object.prototype.hasOwnProperty.call(src, k);
    if (!has && STOCK_QTY_KEYS.indexOf(k) < 0) continue; /* 안 보낸 정보 칸은 건드리지 않는다 */
    var v = has ? src[k] : 0;
    if (STOCK_QTY_KEYS.indexOf(k) >= 0) v = Math.max(0, Number(String(v == null ? "" : v).replace(/[^\d]/g, "")) || 0);
    else v = stockCellValue(k, v);
    if (k === "모델명") v = model;
    var allow = stockRuleViolate(k, v);
    if (allow) return { ok: false, error: "invalid_value", field: k, allowed: allow, message: k + " 값은 시트의 목록에서 골라 주세요: " + allow.join(", ") };
    vals[at] = v;
    written[k] = v;
  }
  for (var c = 0; c < lastCol; c++) if (forms[c]) vals[c] = forms[c];
  range.setValues([vals]);
  return { ok: true, row: target, sheet: def.tab, record: written };
}

/* v25: action:"stock_edit" — 기존 상품의 정보 열만 고친다 (수량·수식·체크박스·다른 열은 그대로).
   body = { row, expect:{ 모델명, 색상, 사이즈 }, data:{ 바꿀 정보 열만 } }
   돌려주는 값: { ok:true, row, updated, record } | { ok:false, error:"row_mismatch"|"row_not_found"|"missing_model", current:{...} } */
function editStock(body) {
  var def = TYPES.inventory;
  var sheet = tabOf(def);
  if (!sheet) return { ok: false, message: "재고 탭이 없습니다: " + def.tab };
  var ix = mapOf(sheet, def);
  if (ix["모델명"] === undefined) return { ok: false, message: "모델 열이 없습니다: " + def.tab };

  var row = Math.floor(Number(body.row));
  if (!row || row < 2) return { ok: false, error: "row_not_found", message: "행 번호가 올바르지 않습니다" };
  var lastRow = findTableLastRow(sheet, ix, def);
  if (row > lastRow) return { ok: false, error: "row_not_found", message: "시트에 없는 행입니다: " + row };

  var lastCol = Math.max(sheet.getLastColumn(), 1);
  var range = sheet.getRange(row, 1, 1, lastCol);
  var vals = range.getValues()[0];
  var disp = range.getDisplayValues()[0];
  var forms = range.getFormulas()[0];

  function cur(k) { var at = ix[k]; return at === undefined ? "" : String(disp[at] == null ? "" : disp[at]).trim(); }
  if (!cur("모델명")) return { ok: false, error: "row_not_found", message: "빈 행은 수정할 수 없습니다" };

  /* 안전 확인 — 앱이 보고 있던 상품(모델명·색상·사이즈)이 그대로인지 */
  var expect = body.expect || {};
  var checked = 0;
  for (var ek in expect) {
    if (!Object.prototype.hasOwnProperty.call(expect, ek)) continue;
    var eat = ix[ek];
    if (eat === undefined) continue;
    checked++;
    var c0 = String(disp[eat] == null ? "" : disp[eat]).trim();
    var w0 = String(expect[ek] == null ? "" : expect[ek]).trim();
    if (c0 !== w0 && !sameNum(c0, w0)) {
      return {
        ok: false, error: "row_mismatch", message: "시트 내용이 바뀌어 수정하지 않았습니다 (" + ek + ")",
        current: { 모델명: cur("모델명"), 색상: cur("색상"), 사이즈: cur("사이즈") }
      };
    }
  }
  if (!checked) return { ok: false, error: "row_mismatch", message: "확인할 값(expect)이 없어 수정하지 않았습니다" };

  var data = body.data || {};
  var updated = 0, written = {};
  for (var i = 0; i < STOCK_EDIT_KEYS.length; i++) {
    var k = STOCK_EDIT_KEYS[i];
    if (!Object.prototype.hasOwnProperty.call(data, k)) continue;
    var at = ix[k];
    if (at === undefined) continue;
    if (forms[at]) continue; /* 수식 칸은 건드리지 않는다 */
    var v = stockCellValue(k, data[k]);
    if (k === "모델명") {
      v = String(v).trim();
      if (!v) return { ok: false, error: "missing_model", message: "모델명을 적어 주세요" };
    }
    var allow = stockRuleViolate(k, v);
    if (allow) return { ok: false, error: "invalid_value", field: k, allowed: allow, message: k + " 값은 시트의 목록에서 골라 주세요: " + allow.join(", ") };
    vals[at] = v;
    written[k] = v;
    updated++;
  }
  if (!updated) return { ok: true, row: row, updated: 0, record: {} };
  /* 값으로 읽어 온 수식 칸은 원래 수식으로 되돌린다 */
  for (var c = 0; c < lastCol; c++) if (forms[c]) vals[c] = forms[c];
  range.setValues([vals]);
  return { ok: true, row: row, updated: updated, record: written };
}

/* v19: 재고 변경 이력 — '재고이력' 탭이 없으면 머리글과 함께 만들고, action:"stock" 의 logs 를 한 줄씩 덧붙인다. */
function stockLogSheet() {
  var ss = book();
  var sh = ss.getSheetByName(STOCK_LOG_TAB);
  if (!sh) {
    sh = ss.insertSheet(STOCK_LOG_TAB);
  }
  var head = sh.getRange(1, 1, 1, STOCK_LOG_HEADERS.length).getDisplayValues()[0];
  var hasHead = false;
  for (var i = 0; i < head.length; i++) {
    if (String(head[i] == null ? "" : head[i]).trim() !== "") { hasHead = true; break; }
  }
  if (!hasHead) {
    sh.getRange(1, 1, 1, STOCK_LOG_HEADERS.length).setValues([STOCK_LOG_HEADERS]);
    try {
      sh.setFrozenRows(1);
      sh.getRange(1, 1, 1, STOCK_LOG_HEADERS.length).setFontWeight("bold");
    } catch (ignore) { }
  } else {
    /* v23: 예전 9열 머리글에는 맨 끝 색상·사이즈 머리글만 덧붙인다 (기존 데이터는 그대로) */
    if (String(head[9] == null ? "" : head[9]).trim() === "") sh.getRange(1, 10).setValue("색상");
    if (String(head[10] == null ? "" : head[10]).trim() === "") sh.getRange(1, 11).setValue("사이즈");
  }
  return sh;
}
/* 재고이력 한 줄의 동일 여부 키 — 재전송·재수집으로 같은 건이 두 번 쌓이지 않게 */
function stockLogRowKey(v) {
  return [
    String(v[0] == null ? "" : v[0]).trim(), String(v[1] == null ? "" : v[1]).trim(),
    String(v[9] == null ? "" : v[9]).trim(), String(v[10] == null ? "" : v[10]).trim(),
    String(v[3] == null ? "" : v[3]).trim(),
    String(v[4] == null ? "" : v[4]).replace(/[,\s]/g, "").replace(/\.0+$/, ""),
    String(v[5] == null ? "" : v[5]).replace(/[,\s]/g, "").replace(/\.0+$/, ""),
    String(v[6] == null ? "" : v[6]).trim()
  ].join("|");
}
function appendStockLog(logs) {
  var list = logs && logs.length !== undefined ? logs : (logs ? [logs] : []);
  if (!list.length) return 0;
  var sh = stockLogSheet();
  /* 이미 시트에 있는 같은 건(최근 50줄)과 이번 요청 안의 중복은 건너뛴다 */
  var seen = {};
  var lastRow = sh.getLastRow();
  if (lastRow >= 2) {
    var tailN = Math.min(lastRow - 1, 50);
    var tail = sh.getRange(lastRow - tailN + 1, 1, tailN, STOCK_LOG_HEADERS.length).getDisplayValues();
    for (var t = 0; t < tail.length; t++) seen[stockLogRowKey(tail[t])] = 1;
  }
  var rows = [];
  /* v24: accepted = 이번 logs 중 '지금 시트에 있는 것이 확인된 줄 수' (새로 적은 줄 + 이미 있던 줄).
     재전송 때 이미 있던 건을 빼고 세면 logged < body.logs.length 가 되어 앱의 '시트 대기' 표시가 영영 안 풀린다. */
  var accepted = 0;
  for (var i = 0; i < list.length; i++) {
    var l = list[i] || {};
    var when = String(l.일시 || "").trim();
    if (!when) when = Utilities.formatDate(new Date(), "Asia/Seoul", "yyyy-MM-dd HH:mm:ss");
    var row = [
      when, String(l.모델명 || ""), String(l.수입사 || ""), String(l.위치 || ""),
      Number(l.변경전) || 0, Number(l.변경후) || 0, String(l.차이 || ""),
      String(l.담당자 || ""), String(l.비고 || ""), String(l.색상 || ""), String(l.사이즈 || "")
    ];
    var rowKey = stockLogRowKey(row);
    if (seen[rowKey]) { accepted++; continue; }
    seen[rowKey] = 1;
    rows.push(row);
    accepted++;
  }
  if (!rows.length) return accepted;
  var start = Math.max(sh.getLastRow() + 1, 2);
  ensureBufferRows_(sh, start + rows.length - 1, ROW_BUFFER_MIN); /* v37: 빈 여분 행 +50줄 버퍼 */
  sh.getRange(start, 1, rows.length, STOCK_LOG_HEADERS.length).setValues(rows);
  /* 시트가 '일시' 문자열을 날짜로 읽어도 00:42:00 처럼 두 자리 시각으로 보이게 */
  try { sh.getRange(start, 1, rows.length, 1).setNumberFormat("yyyy-mm-dd hh:mm:ss"); } catch (ignore) { }
  return accepted;
}

/* v17: 출퇴근 시트 연동 코드는 제거했다 — 출퇴근은 앱 기기(localStorage)에만 저장한다.
   기존 '출퇴근 관리'·'출퇴근기록' 탭은 삭제하지 않고 그대로 둔다. */

/* ---------------------------------------------------------- 타이어 재고 (v33)
   '타이어재고' 탭 — 열: 브랜드 | 규격 | 수량 | 메모.
   한 줄의 이름은 브랜드 + 규격 조합이다 (같은 규격이라도 브랜드가 다르면 다른 줄).
   탭이 없으면 ensureTireSheet_ 가 머리글과 함께 만든다. 읽기(GET)는 탭을 만들지 않는다. */
function tireDefOf_(body) {
  var b = body || {};
  if (b.tab === "fold" || b.kind === "fold" || b.fold === true || b.tab === FOLD_TIRE_TAB) return TYPES.foldtire;
  return TYPES.tire;
}
/* 시트 머리글에서 열 번호(0부터) 찾기 — 7열/4열 레이아웃을 함께 다루려고 헤더 줄을 직접 읽는다 */
function tireColByHeader_(sh, name) {
  var last = Math.max(sh.getLastColumn(), 1);
  var heads = sh.getRange(1, 1, 1, last).getValues()[0];
  var want = normHeader(name);
  for (var i = 0; i < heads.length; i++) {
    if (normHeader(heads[i]) === want) return i;
  }
  return undefined;
}
function tireColLetter_(n) {
  var s = "";
  n = Number(n);
  while (n >= 0) {
    s = String.fromCharCode(65 + (n % 26)) + s;
    n = Math.floor(n / 26) - 1;
  }
  return s;
}
/* 규격 맨 앞 숫자로 인치 칸 글자 — 7열 시트 A열(인치)에 자동으로 적는다 */
function tireInchLabel_(spec) {
  var s = String(spec == null ? "" : spec).replace(/^\s+/, "");
  var m = /^([0-9]+)(?:[.,]([0-9]+))?/.exec(s);
  if (!m) return "";
  var whole = parseInt(m[1], 10);
  if (whole === 700) return "700C";
  if (!whole) return "";
  return m[2] ? whole + "." + m[2] + "인치" : whole + "인치";
}
/* v34: 탭이 있으면 머리글이 비었을 때만 7열 머리글을 채우고, 없으면 7열 머리글과 함께 새로 만든다 (굵게 · 고정 1행) */
function ensureTireTab_(def, sheetName) {
  var sh = tabOf(def);
  if (sh) {
    var head = sh.getRange(1, 1, 1, TIRE7_HEADERS.length).getDisplayValues()[0];
    var hasHead = false;
    for (var i = 0; i < head.length; i++) {
      if (String(head[i] == null ? "" : head[i]).trim() !== "") { hasHead = true; break; }
    }
    if (!hasHead) {
      sh.getRange(1, 1, 1, TIRE7_HEADERS.length).setValues([TIRE7_HEADERS]);
      try {
        sh.setFrozenRows(1);
        sh.getRange(1, 1, 1, TIRE7_HEADERS.length).setFontWeight("bold");
      } catch (ignore) { }
    }
    return sh;
  }
  sh = book().insertSheet(sheetName || def.tab);
  sh.getRange(1, 1, 1, TIRE7_HEADERS.length).setValues([TIRE7_HEADERS]);
  try {
    sh.setFrozenRows(1);
    sh.getRange(1, 1, 1, TIRE7_HEADERS.length).setFontWeight("bold");
  } catch (ignore2) { }
  return sh;
}
function ensureTireSheet_() { return ensureTireTab_(TYPES.tire, TIRE_TAB); }
function ensureFoldTireSheet_() { return ensureTireTab_(TYPES.foldtire, FOLD_TIRE_TAB); }
function tireNum_(v, def) {
  if (v === "" || v === null || v === undefined) return def;
  var d = String(v).replace(/[^\d.-]/g, "");
  var n = Number(d);
  if (!isFinite(n) || n < 0) return def;
  return Math.round(n);
}
/* 앱이 보내는 타이어 레코드를 시트 값으로 정리 — 브랜드 · 규격 · 수량 · 메모 4칸 */
function tireRecordOf_(src) {
  var r = src || {};
  var brand = (r["브랜드"] !== undefined) ? r["브랜드"] : (r["제조사"] !== undefined ? r["제조사"] : r["메이커"]);
  var spec = (r["규격"] !== undefined) ? r["규격"] : r["크기"];
  return {
    브랜드: String(brand == null ? "" : brand).trim(),
    규격: String(spec == null ? "" : spec).trim(),
    수량: tireNum_(r["수량"], 0),
    메모: String(r["메모"] == null ? "" : r["메모"]).trim()
  };
}
function tireEq_(a, b) {
  return String(a == null ? "" : a).trim().toLowerCase() === String(b == null ? "" : b).trim().toLowerCase();
}
function tireLabel_(k) {
  return [k && k.브랜드, k && k.규격, k && k.메모].filter(function (s) { return !!s; }).join(" ");
}
/* 시트 한 줄의 브랜드 · 규격 · 메모 읽기 */
function tireRowKey_(sh, ix, row) {
  function cell(key) {
    var at = ix[key];
    if (at === undefined) return "";
    return String(sh.getRange(row, at + 1).getDisplayValue() || "").trim();
  }
  return { 브랜드: cell("브랜드"), 규격: cell("규격"), 메모: cell("메모") };
}
/* 브랜드 + 규격 (+ 폴드타이어는 메모) 조합으로 시트 행(1-based) 찾기 — 없으면 0.
   want 에 넘긴 값만 대조한다 (브랜드를 안 넘기면 규격만) */
function tireFindRow_(sh, ix, want) {
  var at = ix["규격"];
  var last = Math.max(sh.getLastRow(), 1);
  if (at === undefined || last < 2) return 0;
  var w = want || {};
  var wantSpec = String(w.규격 == null ? "" : w.규격).trim();
  if (!wantSpec) return 0;
  var bAt = ix["브랜드"];
  var hasB = w.브랜드 !== undefined;
  var mAt = ix["메모"];
  var hasM = w.메모 !== undefined && mAt !== undefined;
  var span = [at];
  if (bAt !== undefined) span.push(bAt);
  if (hasM) span.push(mAt);
  var minAt = Math.min.apply(null, span);
  var maxAt = Math.max.apply(null, span);
  var width = maxAt - minAt + 1;
  var vals = sh.getRange(2, minAt + 1, last - 1, width).getDisplayValues();
  for (var i = 0; i < vals.length; i++) {
    var row = vals[i];
    if (!tireEq_(row[at - minAt], wantSpec)) continue;
    if (hasB && bAt !== undefined && !tireEq_(row[bAt - minAt], w.브랜드)) continue;
    if (hasM && !tireEq_(row[mAt - minAt], w.메모)) continue;
    return i + 2;
  }
  return 0;
}
/* expect 대조용 — 브랜드 · 규격 (· 메모) 중 준 값만 남긴다 (옛 크기 도 규격으로) */
function tireExpectNorm_(e) {
  if (!e) return null;
  var out = {};
  if (e["브랜드"] !== undefined && e["브랜드"] !== null) out.브랜드 = String(e["브랜드"]).trim();
  var spec = e["규격"] !== undefined ? e["규격"] : e["크기"];
  if (spec !== undefined && spec !== null) out.규격 = String(spec).trim();
  if (e["메모"] !== undefined && e["메모"] !== null) out.메모 = String(e["메모"]).trim();
  return out;
}
/* 시트 현재 값과 expect 대조 — 어긋나면 { ok:false, key, cur, want } */
function tireExpectOk_(cur, expect) {
  if (!expect) return { ok: true };
  var keys = ["브랜드", "규격"];
  for (var i = 0; i < keys.length; i++) {
    var k = keys[i];
    if (expect[k] === undefined) continue;
    if (!tireEq_(cur[k], expect[k])) return { ok: false, key: k, cur: cur[k], want: expect[k] };
  }
  if (expect.메모 !== undefined && !tireEq_(cur.메모, expect.메모)) return { ok: false, key: "메모", cur: cur.메모, want: expect.메모 };
  return { ok: true };
}
/* body / expect / record 에서 타이어 이름(브랜드 · 규격 · 메모)을 뽑는다 — 뒤에 온 body 가 우선 */
function tirePickKey_(body) {
  var keys = ["브랜드", "제조사", "메이커", "규격", "크기", "spec", "메모"];
  var src = {};
  var layers = [body && body.expect, body && body.record, body];
  for (var L = 0; L < layers.length; L++) {
    var o = layers[L];
    if (!o) continue;
    for (var i = 0; i < keys.length; i++) if (o[keys[i]] !== undefined && o[keys[i]] !== null) src[keys[i]] = o[keys[i]];
  }
  var brand = src["브랜드"] !== undefined ? src["브랜드"] : (src["제조사"] !== undefined ? src["제조사"] : src["메이커"]);
  var spec = src["규격"] !== undefined ? src["규격"] : (src["크기"] !== undefined ? src["크기"] : src["spec"]);
  var out = { 규격: String(spec == null ? "" : spec).trim() };
  if (brand !== undefined) out.브랜드 = String(brand == null ? "" : brand).trim();
  if (src["메모"] !== undefined) out.메모 = String(src["메모"] == null ? "" : src["메모"]).trim();
  return out;
}
function tireSetCell_(sh, ix, row, key, v) {
  var at = ix[key];
  if (at === undefined) return;
  sh.getRange(row, at + 1).setValue(v);
}
/* 수량을 적을 열 — 7열 시트(1층·4층·총수량 수식)면 1층, 옛 4열 시트면 수량 */
function tireQtyCol_(sh, ix) {
  var floorAt = tireColByHeader_(sh, "1층");
  if (floorAt !== undefined) return floorAt;
  return ix["수량"];
}
/* 7열 시트의 계산 칸(인치 A · 총수량 D 수식)을 채운다 — 옛 4열 시트면 아무것도 안 한다 */
function tireFillCalc_(sh, ix, row, rec) {
  var inchAt = tireColByHeader_(sh, "인치");
  if (inchAt !== undefined && rec && rec.규격) sh.getRange(row, inchAt + 1).setValue(tireInchLabel_(rec.규격));
  var totAt = tireColByHeader_(sh, "총수량");
  var eAt = tireColByHeader_(sh, "1층");
  var fAt = tireColByHeader_(sh, "4층");
  if (totAt !== undefined && eAt !== undefined && fAt !== undefined) {
    var eL = tireColLetter_(eAt), fL = tireColLetter_(fAt);
    sh.getRange(row, totAt + 1).setFormula('=IF(AND(' + eL + row + '="",' + fL + row + '=""),"",N(' + eL + row + ')+N(' + fL + row + '))');
  }
}
function tireWrite_(sh, ix, row, rec) {
  tireSetCell_(sh, ix, row, "브랜드", rec.브랜드);
  tireSetCell_(sh, ix, row, "규격", rec.규격);
  var floorAt = tireColByHeader_(sh, "1층");
  if (floorAt !== undefined) {
    /* 7열 시트: 총수량 = 1층 + 4층 이 되도록 1층에 넣는다 (4층은 건드리지 않는다) */
    var fAt = tireColByHeader_(sh, "4층");
    var fv = (fAt !== undefined) ? tireNum_(sh.getRange(row, fAt + 1).getDisplayValue(), 0) : 0;
    sh.getRange(row, floorAt + 1).setValue(Math.max(0, rec.수량 - fv));
  } else {
    tireSetCell_(sh, ix, row, "수량", rec.수량);
  }
  tireSetCell_(sh, ix, row, "메모", rec.메모);
  tireFillCalc_(sh, ix, row, rec);
}
function tireAppend_(sh, ix, rec) {
  var last = findTableLastRow(sh, ix, TYPES.tire);
  var row = Math.max((last || 1) + 1, 2);
  ensureBufferRows_(sh, row, ROW_BUFFER_MIN); /* v37: 빈 여분 행 +50줄 버퍼 */
  tireWrite_(sh, ix, row, rec);
  return row;
}
/* 폴드타이어(memoKey)는 메모까지, 클린쳐타이어는 브랜드+규격으로 찾는다 */
function tireWant_(rec, def) {
  var want = { 브랜드: rec.브랜드, 규격: rec.규격 };
  if (def && def.memoKey) want.메모 = rec.메모;
  return want;
}
/* action:"tire_add" — 브랜드+규격(폴드타이어는 메모까지) 조합이 없으면 새 줄, 이미 있으면 그 줄을 갱신(멱등) */
function tireAdd(body) {
  var def = tireDefOf_(body);
  var sh = def === TYPES.foldtire ? ensureFoldTireSheet_() : ensureTireSheet_();
  var ix = mapOf(sh, def, true);
  var rec = tireRecordOf_(body.record || body);
  if (!rec.규격) return { ok: false, error: "missing_spec", message: "규격을 적어 주세요" };
  var found = tireFindRow_(sh, ix, tireWant_(rec, def));
  if (found) {
    tireWrite_(sh, ix, found, rec);
    return { ok: true, row: found, existed: true, record: rec };
  }
  var row = tireAppend_(sh, ix, rec);
  return { ok: true, row: row, existed: false, record: rec };
}
/* action:"tire_save" — row(시트 행) 또는 이름 조합으로 한 줄을 갱신. 없으면 새로 추가(업서트) */
function tireSave(body) {
  var def = tireDefOf_(body);
  var sh = def === TYPES.foldtire ? ensureFoldTireSheet_() : ensureTireSheet_();
  var ix = mapOf(sh, def, true);
  var rec = tireRecordOf_(body.record || body.data || body);
  if (!rec.규격) return { ok: false, error: "missing_spec", message: "규격을 적어 주세요" };
  var row = Math.floor(Number(body.row)) || 0;
  var expect = tireExpectNorm_(body.expect);
  if (row >= 2 && row <= Math.max(sh.getLastRow(), 1)) {
    var cur = tireRowKey_(sh, ix, row);
    if (!cur.규격) return { ok: false, error: "row_not_found", message: "빈 행은 수정할 수 없습니다", row: row };
    var chk = tireExpectOk_(cur, expect);
    if (!chk.ok) return { ok: false, error: "row_mismatch", message: "시트 내용이 바뀌어 수정하지 않았습니다 (" + chk.key + ")", row: row, key: chk.key };
    var dupAt = tireFindRow_(sh, ix, tireWant_(rec, def));
    if (dupAt && dupAt !== row) return { ok: false, error: "duplicate", message: "이미 있는 타이어입니다: " + tireLabel_(rec), row: dupAt };
    tireWrite_(sh, ix, row, rec);
    return { ok: true, row: row, updated: 1, record: rec };
  }
  var found = tireFindRow_(sh, ix, tireWant_(rec, def));
  if (found) {
    tireWrite_(sh, ix, found, rec);
    return { ok: true, row: found, updated: 1, existed: true, record: rec };
  }
  var newRow = tireAppend_(sh, ix, rec);
  return { ok: true, row: newRow, updated: 1, existed: false, record: rec };
}
/* action:"tire_adjust" — 수량을 +delta (또는 body.수량 으로 직접) 바꾼다. 0 아래로는 내리지 않는다.
   row 가 없으면 브랜드 · 규격 (+ 폴드타이어는 메모) 조합으로 찾는다. 7열 시트에서는 1층에 적는다. */
function tireAdjust(body) {
  var def = tireDefOf_(body);
  var sh = def === TYPES.foldtire ? ensureFoldTireSheet_() : ensureTireSheet_();
  var ix = mapOf(sh, def, true);
  var row = Math.floor(Number(body.row)) || 0;
  var want = tirePickKey_(body);
  if (!row && want.규격) row = tireFindRow_(sh, ix, want);
  if (!row || row < 2 || row > Math.max(sh.getLastRow(), 1)) return { ok: false, error: "row_not_found", message: "타이어를 찾지 못했습니다" + (want.규격 ? ": " + tireLabel_(want) : ""), row: row || 0 };
  var qAt = ix["수량"];
  if (qAt === undefined) return { ok: false, error: "missing_col", message: "수량 열이 없습니다" };
  var floorAt = tireColByHeader_(sh, "1층");
  var fAt = tireColByHeader_(sh, "4층");
  var curTotal, curF = 0;
  if (floorAt !== undefined) {
    /* 7열 시트: 현재 총수량 = 1층 + 4층 (총수량 수식이 비었거나 계산 전이어도 정확하게) */
    curF = (fAt !== undefined) ? tireNum_(sh.getRange(row, fAt + 1).getDisplayValue(), 0) : 0;
    curTotal = tireNum_(sh.getRange(row, floorAt + 1).getDisplayValue(), 0) + curF;
  } else {
    curTotal = tireNum_(sh.getRange(row, qAt + 1).getDisplayValue(), 0);
  }
  var nextTotal;
  if (body["수량"] !== undefined && body["수량"] !== null && body["수량"] !== "") nextTotal = tireNum_(body["수량"], curTotal);
  else nextTotal = curTotal + (Number(body.delta) || 0);
  if (nextTotal < 0) nextTotal = 0;
  if (floorAt !== undefined) {
    var nextE = Math.max(0, nextTotal - curF);
    sh.getRange(row, floorAt + 1).setValue(nextE);
    return { ok: true, row: row, "수량": nextE + curF, before: curTotal };
  }
  sh.getRange(row, qAt + 1).setValue(nextTotal);
  return { ok: true, row: row, "수량": nextTotal, before: curTotal };
}
/* action:"tire_delete" — row(또는 이름 조합)로 찾아 지운다. expect 가 있으면 브랜드 · 규격 (· 메모)을 대조한다 */
function tireDelete(body) {
  var def = tireDefOf_(body);
  var sh = tabOf(def);
  if (!sh) return { ok: false, error: "row_not_found", message: def.tab + " 탭이 없습니다" };
  var ix = mapOf(sh, def, true);
  var row = Math.floor(Number(body.row)) || 0;
  var expect = tireExpectNorm_(body.expect);
  var want = tirePickKey_(body);
  if (!row && want.규격) row = tireFindRow_(sh, ix, want);
  if (!row || row < 2 || row > Math.max(sh.getLastRow(), 1)) return { ok: false, error: "row_not_found", message: "지울 타이어를 찾지 못했습니다", row: row || 0 };
  var cur = tireRowKey_(sh, ix, row);
  if (!cur.규격) return { ok: false, error: "row_not_found", message: "빈 행은 삭제할 수 없습니다", row: row };
  var chk = tireExpectOk_(cur, expect);
  if (!chk.ok) return { ok: false, error: "row_mismatch", message: "시트 내용이 바뀌어 삭제하지 않았습니다 (" + chk.key + ")", row: row, key: chk.key };
  sh.deleteRow(row);
  return { ok: true, deleted: row, row: row };
}

/* ---------------------------------------------------------- v35·v36 슈즈 재고 ('슈즈' 탭, 9열)
   열: 브랜드 | 구분 | 모델명 | 사이즈 | 색상 | 수량 | 메모 | 소비자가 | 가격비고 (v36).
   한 줄의 이름은 브랜드 + 구분 + 모델명 + 사이즈 + 색상 (메모·가격은 이름에 넣지 않는다).
   탭이 없으면 ensureShoeSheet_ 가 9열 머리글과 함께 만든다. 읽기(GET)는 탭을 만들지 않는다.
   기존 7열 탭은 H·I 열이 없어도 mapOf 가 건너뛰어 그대로 읽고 쓴다(하위호환). */
function ensureShoeSheet_() {
  var def = TYPES.shoes;
  var sh = tabOf(def);
  if (sh) {
    var head = sh.getRange(1, 1, 1, SHOE_HEADERS.length).getDisplayValues()[0];
    var hasHead = false;
    for (var i = 0; i < head.length; i++) { if (String(head[i] == null ? "" : head[i]).trim() !== "") { hasHead = true; break; } }
    if (!hasHead) {
      sh.getRange(1, 1, 1, SHOE_HEADERS.length).setValues([SHOE_HEADERS]);
      try { sh.setFrozenRows(1); sh.getRange(1, 1, 1, SHOE_HEADERS.length).setFontWeight("bold"); } catch (ignore) { }
    }
    return sh;
  }
  sh = book().insertSheet(SHOE_TAB);
  sh.getRange(1, 1, 1, SHOE_HEADERS.length).setValues([SHOE_HEADERS]);
  try { sh.setFrozenRows(1); sh.getRange(1, 1, 1, SHOE_HEADERS.length).setFontWeight("bold"); } catch (ignore2) { }
  return sh;
}
function shoeNum_(v, def) {
  if (v === "" || v === null || v === undefined) return def;
  var d = String(v).replace(/[^\d.-]/g, "");
  var n = Number(d);
  if (!isFinite(n) || n < 0) return def;
  return Math.round(n);
}
function shoeRecordOf_(src) {
  var r = src || {};
  return {
    브랜드: String(r["브랜드"] == null ? "" : r["브랜드"]).trim(),
    구분: String(r["구분"] == null ? "" : r["구분"]).trim(),
    모델명: String(r["모델명"] == null ? "" : r["모델명"]).trim(),
    사이즈: String(r["사이즈"] == null ? "" : r["사이즈"]).trim(),
    색상: String(r["색상"] == null ? "" : r["색상"]).trim(),
    수량: shoeNum_(r["수량"], 0),
    메모: String(r["메모"] == null ? "" : r["메모"]).trim(),
    소비자가: shoeNum_(r["소비자가"], 0), /* v36: 국내 소비자가(정가) — 미확인은 0 */
    가격비고: String(r["가격비고"] == null ? "" : r["가격비고"]).trim() /* v36: 정가 연도·출처·해외 참고·미확인 사유 */
  };
}
function shoeEq_(a, b) {
  return String(a == null ? "" : a).trim().toLowerCase() === String(b == null ? "" : b).trim().toLowerCase();
}
function shoeLabel_(k) {
  return [k && k.브랜드, k && k.구분, k && k.모델명, k && k.사이즈, k && k.색상].filter(function (s) { return !!s; }).join(" ");
}
var SHOE_KEY_COLS = ["브랜드", "구분", "모델명", "사이즈", "색상"];
function shoeRowKey_(sh, ix, row) {
  function cell(key) {
    var at = ix[key];
    if (at === undefined) return "";
    return String(sh.getRange(row, at + 1).getDisplayValue() || "").trim();
  }
  return { 브랜드: cell("브랜드"), 구분: cell("구분"), 모델명: cell("모델명"), 사이즈: cell("사이즈"), 색상: cell("색상") };
}
/* 브랜드 + 구분 + 모델명 + 사이즈 + 색상 으로 시트 행(1-based) 찾기 — want 에 넘긴 값만 대조한다 */
function shoeFindRow_(sh, ix, want) {
  var at = ix["모델명"];
  var last = Math.max(sh.getLastRow(), 1);
  if (at === undefined || last < 2) return 0;
  var w = want || {};
  if (!String(w.모델명 == null ? "" : w.모델명).trim()) return 0;
  var cols = [];
  var used = [];
  for (var ki = 0; ki < SHOE_KEY_COLS.length; ki++) {
    var k = SHOE_KEY_COLS[ki];
    if (w[k] === undefined) continue;
    var ca = ix[k];
    if (ca === undefined) continue;
    cols.push(ca); used.push(k);
  }
  if (!cols.length) return 0;
  var minAt = Math.min.apply(null, cols), maxAt = Math.max.apply(null, cols);
  var width = maxAt - minAt + 1;
  var vals = sh.getRange(2, minAt + 1, last - 1, width).getDisplayValues();
  for (var i = 0; i < vals.length; i++) {
    var row = vals[i], ok = true;
    for (var c = 0; c < cols.length; c++) {
      if (!shoeEq_(row[cols[c] - minAt], w[used[c]])) { ok = false; break; }
    }
    if (ok) return i + 2;
  }
  return 0;
}
function shoeExpectNorm_(e) {
  if (!e) return null;
  var out = {};
  for (var i = 0; i < SHOE_KEY_COLS.length; i++) {
    var k = SHOE_KEY_COLS[i];
    if (e[k] !== undefined && e[k] !== null) out[k] = String(e[k]).trim();
  }
  return out;
}
function shoeExpectOk_(cur, expect) {
  if (!expect) return { ok: true };
  for (var i = 0; i < SHOE_KEY_COLS.length; i++) {
    var k = SHOE_KEY_COLS[i];
    if (expect[k] === undefined) continue;
    if (!shoeEq_(cur[k], expect[k])) return { ok: false, key: k, cur: cur[k], want: expect[k] };
  }
  return { ok: true };
}
function shoePickKey_(body) {
  var out = {};
  var layers = [body && body.expect, body && body.record, body];
  for (var L = 0; L < layers.length; L++) {
    var o = layers[L];
    if (!o) continue;
    for (var i = 0; i < SHOE_KEY_COLS.length; i++) {
      var k = SHOE_KEY_COLS[i];
      if (o[k] !== undefined && o[k] !== null) out[k] = String(o[k]).trim();
    }
  }
  return out;
}
function shoeWrite_(sh, ix, row, rec) {
  for (var i = 0; i < TYPES.shoes.cols.length; i++) {
    var k = TYPES.shoes.cols[i].k;
    var at = ix[k];
    if (at === undefined) continue;
    sh.getRange(row, at + 1).setValue(rec[k] === undefined ? "" : rec[k]);
  }
}
function shoeAppend_(sh, ix, rec) {
  var last = findTableLastRow(sh, ix, TYPES.shoes);
  var row = Math.max((last || 1) + 1, 2);
  ensureBufferRows_(sh, row, ROW_BUFFER_MIN); /* v37: 빈 여분 행 +50줄 버퍼 */
  shoeWrite_(sh, ix, row, rec);
  return row;
}
/* action:"shoe_add" — 브랜드+구분+모델명+사이즈+색상 조합이 없으면 새 줄, 있으면 그 줄을 갱신(멱등) */
function shoeAdd(body) {
  var sh = ensureShoeSheet_();
  var ix = mapOf(sh, TYPES.shoes, true);
  var rec = shoeRecordOf_(body.record || body);
  if (!rec.모델명) return { ok: false, error: "missing_model", message: "모델명을 적어 주세요" };
  var want = { 브랜드: rec.브랜드, 구분: rec.구분, 모델명: rec.모델명, 사이즈: rec.사이즈, 색상: rec.색상 };
  var found = shoeFindRow_(sh, ix, want);
  if (found) { shoeWrite_(sh, ix, found, rec); return { ok: true, row: found, existed: true, record: rec }; }
  var row = shoeAppend_(sh, ix, rec);
  return { ok: true, row: row, existed: false, record: rec };
}
/* action:"shoe_save" — row(시트 행) 또는 이름 조합으로 한 줄을 갱신. 없으면 새로 추가(업서트) */
function shoeSave(body) {
  var sh = ensureShoeSheet_();
  var ix = mapOf(sh, TYPES.shoes, true);
  var rec = shoeRecordOf_(body.record || body.data || body);
  if (!rec.모델명) return { ok: false, error: "missing_model", message: "모델명을 적어 주세요" };
  var row = Math.floor(Number(body.row)) || 0;
  var expect = shoeExpectNorm_(body.expect);
  var want = { 브랜드: rec.브랜드, 구분: rec.구분, 모델명: rec.모델명, 사이즈: rec.사이즈, 색상: rec.색상 };
  if (row >= 2 && row <= Math.max(sh.getLastRow(), 1)) {
    var cur = shoeRowKey_(sh, ix, row);
    if (!cur.모델명) return { ok: false, error: "row_not_found", message: "빈 행은 수정할 수 없습니다", row: row };
    var chk = shoeExpectOk_(cur, expect);
    if (!chk.ok) return { ok: false, error: "row_mismatch", message: "시트 내용이 바뀌어 수정하지 않았습니다 (" + chk.key + ")", row: row, key: chk.key };
    var dupAt = shoeFindRow_(sh, ix, want);
    if (dupAt && dupAt !== row) return { ok: false, error: "duplicate", message: "이미 있는 슈즈입니다: " + shoeLabel_(rec), row: dupAt };
    shoeWrite_(sh, ix, row, rec);
    return { ok: true, row: row, updated: 1, record: rec };
  }
  var found = shoeFindRow_(sh, ix, want);
  if (found) { shoeWrite_(sh, ix, found, rec); return { ok: true, row: found, updated: 1, existed: true, record: rec }; }
  var newRow = shoeAppend_(sh, ix, rec);
  return { ok: true, row: newRow, updated: 1, existed: false, record: rec };
}
/* action:"shoe_adjust" — 수량을 +delta (또는 body.수량 으로 직접) 바꾼다. 0 아래로는 내리지 않는다. */
function shoeAdjust(body) {
  var sh = ensureShoeSheet_();
  var ix = mapOf(sh, TYPES.shoes, true);
  var row = Math.floor(Number(body.row)) || 0;
  var want = shoePickKey_(body);
  if (!row && want.모델명) row = shoeFindRow_(sh, ix, want);
  if (!row || row < 2 || row > Math.max(sh.getLastRow(), 1)) return { ok: false, error: "row_not_found", message: "슈즈를 찾지 못했습니다" + (want.모델명 ? ": " + shoeLabel_(want) : ""), row: row || 0 };
  var qAt = ix["수량"];
  if (qAt === undefined) return { ok: false, error: "missing_col", message: "수량 열이 없습니다" };
  var cur = shoeNum_(sh.getRange(row, qAt + 1).getDisplayValue(), 0);
  var next;
  if (body["수량"] !== undefined && body["수량"] !== null && body["수량"] !== "") next = shoeNum_(body["수량"], cur);
  else next = cur + (Number(body.delta) || 0);
  if (next < 0) next = 0;
  sh.getRange(row, qAt + 1).setValue(next);
  return { ok: true, row: row, "수량": next, before: cur };
}
/* action:"shoe_delete" — row(또는 이름 조합)로 찾아 지운다. expect 가 있으면 5키를 대조한다 */
function shoeDelete(body) {
  var sh = tabOf(TYPES.shoes);
  if (!sh) return { ok: false, error: "row_not_found", message: SHOE_TAB + " 탭이 없습니다" };
  var ix = mapOf(sh, TYPES.shoes, true);
  var row = Math.floor(Number(body.row)) || 0;
  var expect = shoeExpectNorm_(body.expect);
  var want = shoePickKey_(body);
  if (!row && want.모델명) row = shoeFindRow_(sh, ix, want);
  if (!row || row < 2 || row > Math.max(sh.getLastRow(), 1)) return { ok: false, error: "row_not_found", message: "지울 슈즈를 찾지 못했습니다", row: row || 0 };
  var cur = shoeRowKey_(sh, ix, row);
  if (!cur.모델명) return { ok: false, error: "row_not_found", message: "빈 행은 삭제할 수 없습니다", row: row };
  var chk = shoeExpectOk_(cur, expect);
  if (!chk.ok) return { ok: false, error: "row_mismatch", message: "시트 내용이 바뀌어 삭제하지 않았습니다 (" + chk.key + ")", row: row, key: chk.key };
  sh.deleteRow(row);
  return { ok: true, deleted: row, row: row };
}

function sameNum(a, b) {
  var x = String(a == null ? "" : a).replace(/[,\s]/g, "").replace(/\.0+$/, "");
  var y = String(b == null ? "" : b).replace(/[,\s]/g, "").replace(/\.0+$/, "");
  return x === y;
}

/* ---------------------------------------------------------- 도구 */
/* 셀 값 하나를 앱이 쓰는 형식으로. def.text 탭(정비동의서 등)은 숫자 변환 없이 글자 그대로 둔다
   (전화번호 010… 의 앞 0 이 사라지지 않게). */
function cellVal(def, src, at, key) {
  if (at === undefined) return "";
  var raw = src[at];
  if (def && def.text) return raw == null ? "" : String(raw).trim();
  /* 타임스탬프처럼 시각까지 있어야 하는 열은 normFast 가 날짜만 남기지 않도록 그대로 둔다 */
  if (def && def.time && key && def.time.indexOf(key) >= 0) return raw == null ? "" : String(raw).trim();
  return normFast(raw);
}

/* 표시값(문자열)을 앱이 쓰는 형식으로 — Date 변환 없이 문자열만 다룬다 */
function normFast(v) {
  if (v === null || v === undefined) return "";
  var s = String(v).trim();
  if (s === "") return "";
  /* 순수 숫자(재고·금액)는 숫자로 */
  if (/^-?\d+(\.\d+)?$/.test(s)) return Number(s);
  /* 2026-01-05 / 2026. 1. 5 / 2026/1/5 → yyyy-MM-dd */
  var m = /^(\d{4})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\.?$/.exec(s);
  if (m) return m[1] + "-" + pad2(m[2]) + "-" + pad2(m[3]);
  /* 26. 6. 8 (시트 표시 서식 'yy. mm. dd') → 2026-06-08 */
  var y = /^(\d{2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\.?$/.exec(s);
  if (y) return "20" + y[1] + "-" + pad2(y[2]) + "-" + pad2(y[3]);
  /* 2026-01-05T09:00:00… / 2026-01-05 09:00:00 → 날짜만 */
  var t = /^(\d{4}-\d{2}-\d{2})[T\s]\d{1,2}:\d{2}/.exec(s);
  if (t) return t[1];
  return s;
}

function pad2(v) {
  v = String(v);
  return v.length < 2 ? "0" + v : v;
}

function iso(d) {
  return Utilities.formatDate(d, "Asia/Seoul", "yyyy-MM-dd");
}

function out(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
