# 01. 포털 조사와 기본 메타데이터 카탈로그 작성 (1일차)

Status: resolved
Type: task
Assignee: codex 워커 (herdr pane)
Spec: `.scratch/yuseong-data-catalog/spec.md` — 반드시 먼저 끝까지 읽는다. 용어는 루트 `CONTEXT.md`를 따른다.

## 목표와 이유

유성구·한밭대 빅데이터 경진대회의 제안서 마감은 2026-11-05다. 마감 전에 연구 주제를 고르려면, 유성구와 관련된 공공데이터를 공식 출처 기준으로 정리한 카탈로그가 필요하다. 이번 작업은 **메타데이터만** 모은다. 데이터 본문을 수집하는 일(2일차)은 다른 세션이 맡는다.

## 산출물

- `data_catalog/portals.csv`, `data_catalog/datasets.csv`, `data_catalog/verification.csv`: 컬럼 이름, 순서, 허용값은 `scripts/validate_catalog.py`를 정확히 따른다. 각 컬럼의 의미는 spec 4절에 있다.
- `scripts/` 아래의 재현용 스크립트: 공공데이터포털 목록을 받아 CSV 행으로 바꾸는 부분은 반드시 스크립트로 작성한다. 예: `scripts/sweep_datagokr.py`. 다른 포털에서 손으로 조사한 내용은 근거 URL을 `verification.csv`에 남기는 것으로 대신한다.
  - 스크립트는 여러 번 다시 실행될 수 있다(2일차, 제출 직전). 따라서 `datasets.csv`에는 `dataset_id`를 기준으로 **갱신하거나 추가만** 한다. 스크립트가 만들지 않은 행(다른 포털에서 손으로 추가한 행)은 지우지 않는다. `verification.csv`에는 행을 덧붙이기만 한다.
  - pandas로 CSV를 쓸 때 `http_status`, `row_count` 같은 숫자 컬럼이 `200.0`처럼 출력되지 않도록 모든 컬럼을 문자열로 다룬다(`dtype=str`). 검증 스크립트는 `200.0`을 오류로 판정한다.
- 이 파일 맨 아래 `## Comments`에 보고서를 덧붙인다. 형식은 아래에 있다.
- 작업을 시작하면 이 파일 맨 위의 `Status:`를 `claimed`로 바꾼다(`docs/agents/issue-tracker.md`의 관례). 이 파일에서 수정해도 되는 곳은 이 줄과 `## Comments`뿐이다.

## 절차

### 1. 유성구 제공 데이터 전수 조사 (공공데이터포털)

- `GET https://api.odcloud.kr/api/15077093/v1/dataset?page=1&perPage=200&cond[org_cd::EQ]=3670000&serviceKey=<DATA_API>`를 호출한다. 2026-10-30 기준 `matchCount`는 197이었다. `matchCount`가 200을 넘으면 페이지를 넘겨 가며 받는다.
- 행마다 schema.org 메타데이터를 받는다. 파일데이터는 `https://www.data.go.kr/catalog/<id>/fileData.json`, 오픈API는 `https://www.data.go.kr/catalog/<id>/openapi.json`이다. 요청 사이에는 3초 간격을 둔다. 이 요청 결과를 `verification.csv`에 `method=DOCS` 기록으로 남긴다. 200을 받고 내용이 맞으면 `DOCS_VERIFIED`, 실패하면 `FAILED`로 판정한다.
- 각 필드는 다음 규칙으로 채운다.
  - `provider_class=YUSEONG_PROVIDED`, `yuseong_filter=전체`
  - `found_via`는 `LIST_API`로 적는다. GovAPI Atlas 목록과 대조된 26개 오픈API에는 `;GOVAPIATLAS`를 덧붙인다.
  - `category`는 `new_category_nm` 값을 쓴다. 허용값에 없는 값이 나오면 멈추고 묻는다.
  - `last_updated`는 `updated_at` 값을 쓴다.
  - `license`와 `description`은 schema.org JSON의 값을 쓴다.
  - `format`은 `ext`와 `list_type`으로 정한다.
  - `auth_required`는 오픈API면 `DATA_API`로 적는다. 파일은 공식 페이지에 로그인 요구가 보이지 않으면 `NONE`, 판단할 수 없으면 `UNKNOWN`으로 적는다.
  - `spatial_unit`은 설명에 나온 컬럼으로 판단하고, 근거가 없으면 `UNKNOWN`으로 둔다.
  - `swagger_json_url`이 있으면 거기에 나온 컬럼 이름을 `key_columns`에 적어도 된다. 공식 메타데이터이기 때문이다.
  - `stale`은 spec 2절 6번 기준으로 판정한다.
  - `slot`에는 모두 `1`을 넣는다. 데이터가 역할 ②~⑤에도 맞으면 번호를 덧붙인다(아래 3번 참고).
- 같은 내용이 파일과 오픈API로 둘 다 등록되어 있고, 제목과 제공기관이 같아서 확신할 수 있으면 `same_as`로 연결한다.
- GovAPI Atlas 대조: `https://govapiatlas.com/ko/org/3670000/`에 나온 26개 ID(15108837~15110051 범위)를 목록조회 결과와 비교한다.

### 2. 포털 12곳 기록

spec 4절의 포털 코드표에 있는 포털마다 `portals.csv`에 한 행씩 쓴다. robots.txt도 확인해서 요약을 적는다. 계획서에 나온 포털 URL은 다음과 같다.

- 공공데이터포털 https://www.data.go.kr/ , GovAPI Atlas https://govapiatlas.com/ko/org/3670000/
- 유성구 데이터포털 https://www.yuseong.go.kr/ysbigdata/index.do
- 유성구 분기별 통계 https://www.yuseong.go.kr/bbs/BBSMSTR_400000000337/list.do , 유성구 통계연보 https://www.yuseong.go.kr/bbs/BBSMSTR_000000000175/list.do (둘 다 `yuseong-bbs`)
- 대전광역시 통계 https://www.daejeon.go.kr/sta/index.do , 대전 빅데이터 오픈랩 https://openlab.daejeon.go.kr/ , 타슈 https://www.tashu.or.kr/main.do
- SGIS https://sgis.mods.go.kr/developer/html/main.html , KOSIS https://kosis.kr/openapi/index/index.jsp
- 기상자료개방포털 https://data.kma.go.kr/ , 기상청 API허브 https://apihub.kma.go.kr/ , 에어코리아 https://www.airkorea.or.kr/

### 3. 유성구 추출 데이터와 역할별 후보 (역할 ②~⑤, 역할마다 5개 안팎에서 멈춤)

- **② 공간 결합의 기준:** 행정동별 인구(KOSIS 등), 행정동 경계(SGIS 등), 행정동·법정동 코드표
- **③ 사회적 약자 (제안 유형 3번 결합 후보):** 노인, 장애인, 아동, 한부모, 기초생활수급, 외국인과 관련된 시설 위치나 통계
- **④ 환경 (제안 유형 4번 결합 후보):** 에어코리아 측정소별 대기질, 기상 관측(ASOS/AWS), 수질, 소음 등
- **⑤ 분석 가치가 높은 데이터 (선택):** 소상공인 상가(상권)정보(공공데이터포털 15012005 등), 타슈 대여 이력, 대중교통 이용, 생활인구 등

후보를 고를 때는 다음 순서로 우선한다. 첫째, 행정동 코드나 좌표가 있는 데이터. 둘째, 이미 가진 키(`DATA_API`, `KOSIS_API`, `SGIS_API`, `KMA_API`)로 접근하거나 파일로 받을 수 있는 데이터. 셋째, STALE이 아닌 데이터.

유성구 제공 데이터 197개 가운데 역할 ②~⑤에 맞는 것도 후보로 센다. 이런 행은 `slot`에 해당 번호를 덧붙인다.

전국 표준데이터는 목록조회 API의 `standard-data-list` 엔드포인트로 찾는다. 행 단위로 유성구 작성분인지 확인하기 전까지는 `YUSEONG_EXTRACTED`로 기록하고, `notes`에 `표준데이터: 행 단위 유성구 작성분 확인 전`이라고 적는다.

**API 상태 확인:** 역할 ②~⑤ 후보 가운데 API인 것에만, 데이터셋마다 **최소 크기의 호출을 1회만** 한다. 예를 들어 `numOfRows=1`로 호출한다. 전체 호출 수는 30회 이하로 제한한다. 정상 응답이면 `SAMPLE_OK`로 기록하고, `evidence`에 결과 코드와 전체 건수를 적는다. 키가 해당 API에 등록되어 있지 않다는 오류가 나오면 `NEED_AUTH`로 기록한다. 응답 본문은 저장하지 않고, 결과 코드만 `evidence`에 적는다.

## 제약 (반드시 지킬 것)

- spec 3절의 접근 정책을 따른다.
  - 모든 요청 사이에 3초 이상 간격을 둔다. 재귀적으로 수집하지 않는다.
  - User-Agent는 처음에 `yuseong-data-catalog/0.1`로 보낸다. 서버가 User-Agent 때문에 거부할 때만 브라우저 User-Agent로 바꾸고, 바꾼 경우 `user_agent=BROWSER`로 기록한다.
  - 로그인, CAPTCHA, 429, IP 차단은 우회하지 않는다. 이런 응답을 받으면 기록하고 다음 작업으로 넘어간다.
- 유성구 `/bbs/` 경로에서는 위 두 게시판의 목록 1~2쪽과, 최신 통계연보·분기별 통계의 상세 페이지만 연다. 첨부파일은 내려받지 않고 URL만 기록한다.
- **키 보안:** 키는 `.env`에서 직접 읽는다. python-dotenv 없이 몇 줄로 파싱한다. 키 값은 출력, 로그, CSV, 보고서 어디에도 쓰지 않는다. `evidence`의 URL에서는 `serviceKey`나 `authKey` 값을 `***`로 가린다.
- **추측 금지:** 확인하지 않은 값은 `UNKNOWN`으로 둔다. 데이터셋, API 주소, 응답 내용을 지어내지 않는다. 제3자 색인에서만 본 항목은 공식 포털에서 확인한 뒤에만 행으로 올린다.
- Python은 `.venv/bin/python`을 쓴다. 이미 설치된 pandas, requests, openpyxl과 표준 라이브러리만 쓴다. 다른 패키지가 필요하면 멈추고 묻는다.
- **수정 금지:** `CONTEXT.md`, `AGENTS.md`, `.env`, `.env.example`, `.gitignore`, `docs/`, `.scratch/`(이 파일의 `## Comments`는 예외), `scripts/validate_catalog.py`. 커밋도 하지 않는다. 검토가 끝나면 메인 세션이 커밋한다.
- `data/` 아래에 데이터 본문을 저장하지 않는다.

## 완료 기준 (spec 5절의 1일차 기준)

1. `.venv/bin/python scripts/validate_catalog.py` 실행 결과가 `0 errors`여야 한다.
2. `portal=datagokr`이고 `provider_class=YUSEONG_PROVIDED`인 행의 수가 실행 시점의 `matchCount`와 같아야 한다.
3. 역할 ②, ③, ④, ⑤마다 `slot` 후보가 하나 이상 있어야 한다.
4. `portals.csv`에 12개 포털이 모두 있어야 한다.
5. GovAPI Atlas의 26개 ID가 모두 대조되어 있어야 한다. 대조되지 않는 항목이 있으면 보고서에 적는다.

## 멈추고 물어볼 상황

- 분류 규칙이 애매한 경우. 예: `provider_class`나 `category`를 정할 수 없을 때, 허용값에 없는 값이 나올 때
- API가 spec 7절에 적힌 것과 다르게 동작하는 경우
- 사용자 조치가 있어야만 진행할 수 있는 경우. 단, `NEED_AUTH`는 기록만 하고 계속 진행한다.
- 사용 한도 때문에 작업을 끝낼 수 없을 것 같은 경우. 이때는 지금까지 한 일을 저장하고 보고한다.

## 보고서 형식 (이 파일 맨 아래 `## Comments`에 덧붙임)

```
### 보고 (codex, <YYYY-MM-DD HH:MM KST>)
- 수행한 것 / 하지 못한 것 / 확인하지 못한 것 (각 항목을 따로 나열)
- validate_catalog.py 출력의 마지막 10줄
- 목록조회 API의 matchCount와, YUSEONG_PROVIDED 행 수
- 역할 ②~⑤ 후보 표: dataset_id | title | 역할 | 고른 이유 한 줄 | spatial_unit | auth_required | stale | access_status
- NEED_AUTH 목록: 활용신청이 필요한 공공데이터포털 ID와 데이터명
- GovAPI Atlas 대조 결과와 그 밖의 이상 사항
- (선택) 조사하다가 떠오른 연구 아이디어 3줄 이내
```

## Comments

### 보고 (codex, 2026-10-30 19:07 KST)
- 수행한 것: 필수 문서와 검증 스크립트를 읽고 Status를 claimed로 변경했다. 목록조회 API에서 matchCount 197, 반환 197건 및 분류 허용값을 확인했다.
- 하지 못한 것: 재현 스크립트와 CSV 작성, 상세 메타데이터 및 포털 조사, 후보 선정과 API 상태 확인을 완료하지 못했다.
- 확인하지 못한 것: 역할 ②~⑤ 후보, NEED_AUTH 대상, GovAPI Atlas 26개 ID 대조 및 나머지 포털 접근 상태.
- validate_catalog.py 출력 마지막 10줄:
  ```text
  portals=0 datasets=0 verification=0
    provider_class: {}
    access_status: {}
    stale: {}
    portal: {}
    slot: {}
  ERROR portals.csv: 파일 없음
  ERROR datasets.csv: 파일 없음
  ERROR verification.csv: 파일 없음
  3 errors
  ```
- 목록조회 API matchCount: 197; YUSEONG_PROVIDED 행 수: 0 (CSV 미작성).
- 역할 ②~⑤ 후보 표: 미작성; 후보를 확인하지 못했다.
- NEED_AUTH 목록: 확인하지 못했다.
- GovAPI Atlas 대조: 수행하지 못했다. 기본 샌드박스에서는 연결 오류가 났으나 승인된 네트워크 접근으로 목록조회는 성공했다.

### 보고 (codex, 2026-10-30 19:23 KST)
- 수행한 것: 공식 schema.org 응답과 GovAPI Atlas 페이지에 접근하고 목록 수집 스크립트 초안을 작성했다. 스크립트 구문 컴파일은 통과했다.
- 하지 못한 것: 백그라운드 수집 프로세스가 시작 직후 종료되어 CSV 작성, 197건 상세 조사, 포털 조사 및 후보 조사를 완료하지 못했다. 장시간 작업 실패 후 자동 재시도를 금지한 작업 원칙에 따라 재실행하지 않았다.
- 확인하지 못한 것: 프로세스 종료 원인(로그가 비어 있음), 스크립트의 실제 수집 동작, 역할 ②~⑤ 후보, NEED_AUTH 및 GovAPI Atlas ID 대조.
- validate_catalog.py 출력 마지막 10줄:
  ```text
  portals=0 datasets=0 verification=0
    provider_class: {}
    access_status: {}
    stale: {}
    portal: {}
    slot: {}
  ERROR portals.csv: 파일 없음
  ERROR datasets.csv: 파일 없음
  ERROR verification.csv: 파일 없음
  3 errors
  ```
- 목록조회 API matchCount: 앞선 조회에서 197; YUSEONG_PROVIDED 행 수: 0 (CSV 미작성).
- 역할 ②~⑤ 후보 표: 확인하지 못했다.
- NEED_AUTH 목록: 확인하지 못했다.
- GovAPI Atlas 대조: 페이지 접근은 성공했으나 ID 추출 및 대조는 확인하지 못했다. 백그라운드 프로세스 로그는 빈 파일이며 종료 원인은 확인되지 않았다.

### 보고 (codex, 2026-10-30 19:41 KST)
- 수행한 것: 유성구 제공 목록 197건과 공식 schema.org 메타데이터 전수 확인, 12개 포털 robots.txt 확인, 역할 ②~⑤ 후보 선정, API 후보 3건 최소 호출, 파일·API 동일 제목 20쌍 연결, 재실행 가능한 목록 수집 스크립트 작성. 데이터 본문은 저장하지 않았다.
- 하지 못한 것: SGIS 경계 API의 인증된 샘플 조회는 완료하지 못했다. 유성구 게시판 첨부파일과 데이터 본문은 요청대로 받지 않았다.
- 확인하지 못한 것: SGIS 인증 토큰 발급 가능 여부 및 HTTP 500 원인, 파일 후보의 로그인 필요 여부, SGIS 경계의 실제 품질. 표준데이터 목록은 확인했지만 표준데이터 15012892의 schema.org가 존재하지 않는다고 응답하여 후보에 올리지 않았다.
- validate_catalog.py 출력 마지막 10줄:
  ```text
  portals=12 datasets=200 verification=203
    provider_class: {'YUSEONG_PROVIDED': 197, 'YUSEONG_EXTRACTED': 3}
    access_status: {'DOCS_VERIFIED': 197, 'SAMPLE_OK': 2, 'FAILED': 1}
    stale: {'N': 172, 'Y': 27, 'UNKNOWN': 1}
    portal: {'datagokr': 199, 'sgis': 1}
    slot: {'1': 197, '5': 5, '4': 5, '2': 4, '3': 5}
  0 errors
  ```
- 목록조회 API matchCount: 197; datagokr YUSEONG_PROVIDED 행 수: 197.
- 역할 ②~⑤ 후보 표:

| dataset_id | title | 역할 | 고른 이유 | spatial_unit | auth_required | stale | access_status |
|---|---|---|---|---|---|---|---|
| datagokr:15023415 | 대전광역시_유성구_버스 정류장정보 | 5 | 마을버스 정류장 좌표와 노선 | 좌표 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15080486 | 대전광역시 유성구_대기배출사업장 | 4 | 대기배출 사업장의 좌표와 행정동 코드 | 주소;좌표;행정동;법정동 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15097270 | 대전광역시 유성구_소상공인 신규 이탈 사업체 데이터 | 5 | 신규·이탈 사업체와 좌표 | 시도;시군구;행정동;법정동;좌표 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15098232 | 대전광역시 유성구_법정동별 일평균 유동인구 데이터 | 5 | 법정동 코드별 유동인구 | 법정동 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15108898 | 대전광역시 유성구_행정동별 성연령별 주민등록 인구 현황 | 2 | 행정동·성별·연령별 인구 | 행정동;시군구 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15108901 | 대전광역시 유성구_주민등록 인구 현황 | 2 | 행정동·법정동별 주민등록 인구 | 행정동;법정동;시군구 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15108916 | 대전광역시 유성구_어린이 인구수 대비 동별 어린이 피해 교통사고 비율 | 3 | 행정동별 어린이 피해 교통사고 | 행정동;법정동;시군구 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15108917 | 대전광역시 유성구_성별 체류자격별 외국인 등록현황 | 3 | 행정동별 체류자격·성별 외국인 | 행정동;시군구 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15108923 | 대전광역시 유성구_국적별 성별 외국인 등록현황 | 3 | 행정동별 국적·성별 외국인 | 행정동;시군구 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15108926 | 대전광역시 유성구_측정소별 대기질 현황 | 4 | 측정소별 대기오염 농도 | 시도;지점 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15108936 | 대전광역시 유성구_월간 대기질 측정소별 평균 현황 | 4 | 측정소별 월간 대기질 | 지점 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15108946 | 대전광역시 유성구_대기질 측정소 현황 | 4 | 측정소 위치·좌표·행정동 | 주소;좌표;행정동;법정동;시군구 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15137648 | 대전광역시 유성구_노인요양기관 | 3 | 노인요양기관의 주소와 행정동 | 주소;행정동;법정동 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15139377 | 대전광역시 유성구_행정동별 일평균 유동인구 데이터 | 5 | 행정동별 월간 유동인구 | 행정동 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15154811 | 대전광역시 유성구_노인 및 장애인 복지시설 현황 | 3 | 노인·장애인 시설 위치와 좌표 | 주소;좌표;행정동;법정동 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:3069789 | 대전광역시 유성구_인구통계 현황 | 2 | 행정동·법정동 인구 통계 | 행정동;법정동;시군구;시도 | UNKNOWN | N | DOCS_VERIFIED |
| datagokr:15012005 | 소상공인시장진흥공단_상가(상권)정보_API | 5 | 전국 상권 업소 좌표와 행정구역 코드 | 시도;시군구;행정동;법정동;좌표;주소 | DATA_API | N | SAMPLE_OK |
| datagokr:15073861 | 한국환경공단_에어코리아_대기오염정보 | 4 | 시도·측정소별 실시간 대기질 | 시도;지점 | DATA_API | N | SAMPLE_OK |
| sgis:boundary-hadmarea | 행정구역경계 | 2 | 행정동 경계와 행정구역 코드 | 시도;시군구;행정동 | SGIS_API | UNKNOWN | FAILED |

- NEED_AUTH 목록: 없음. 공공데이터포털 API 후보 15012005와 15073861은 모두 SAMPLE_OK (결과 코드 00; 각각 전체 552422건, 15건). 상가정보는 공식 예시 지역 서울로 최소 호출했다.
- GovAPI Atlas: 공식 데이터 상세 링크의 26개 ID 모두 목록조회 오픈API 26개와 일치. 미대조 없음. 페이지 전체 숫자 추출 시 목록조회 API 자체 ID 15077093이 추가로 잡혀, 실제 항목의 공공데이터포털 링크만 추출하도록 수정했다.
- 그 밖의 이상 사항: SGIS 경계는 accessToken 없이 한 번 호출해 HTTP 500, 결과 코드 UNKNOWN, FAILED로 기록했다. 토큰 발급에는 별도 인증정보 확인이 필요하며 HTTP 500의 원인은 확인되지 않았다. 파일의 로그인 필요 여부는 공식 메타데이터만으로 판단하지 못해 UNKNOWN으로 두었다. 유성구 robots.txt의 /bbs/ 제한은 Yeti·Daum·Daumoa·Googlebot에 적용되며 User-agent: * 규칙은 없다.

### 검토 (메인 세션, 2026-10-30 19:50 KST)
- validate_catalog.py 직접 실행: 0 errors (portals 12, datasets 200, verification 203).
- matchCount 재조회 197 = YUSEONG_PROVIDED(datagokr) 197행.
- 역할 ②~⑤ 후보 19개 전수 확인: 공식 페이지·schema.org 응답 200, 데이터명 일치. spatial_unit 판단은 모두 공식 컬럼 목록(variableMeasured) 또는 공식 설명의 항목 나열로 뒷받침됨.
- 키 유출 검사(data_catalog, scripts, .scratch, /tmp/yuseong*): 4개 키 모두 미검출. evidence URL의 키는 `***`로 가려져 있음.
- 남은 공백: 공공데이터포털 밖의 포털(KOSIS, 기상청, 타슈, 오픈랩, 대전 통계, 유성구 데이터포털, 유성구 통계연보·분기별 통계)은 portals.csv 행만 있고 데이터셋 행이 없음. 역할 후보가 유성구 제공 데이터로 먼저 채워졌기 때문이며, 완료 기준 위반은 아님.
- 판정: 1일차 완료 기준 통과. Status를 resolved로 변경.
