# 유성구 공공데이터 카탈로그 (1차 제안서 준비용)

Status: ready-for-agent
작성: 2026-10-30 (grilling 세션 결과). 용어는 루트 `CONTEXT.md`를 따른다.

## 1. 목적과 일정

- 2026학년도 전국 대학(원)생 빅데이터 분석 경진대회(유성구·국립한밭대 공동 주최)의 **참가신청서와 평가제안서를 2026-11-05(목)까지** 이메일로 제출한다. 근거: `docs/대회_공고문.pdf`(2026-10-27 재안내본).
- 평가제안서 양식은 자유 형식이며 항목은 `출품 제안 제목 / 아이디어 개요 / 아이디어 설명 / 성과 도출 과정`이다. 따라서 예비 분석 결과를 제안서에 담는 것을 목표로 한다.
- 카탈로그는 **주제 선정을 위한 수단**이며 약 2일로 제한한다.
  - **1일차 (10-30 저녁 ~ 10-31):** 포털 조사와 기본 메타데이터 작성. codex 워커가 담당한다 (`issues/01-portal-sweep.md`).
  - **2일차:** 대표 데이터셋 5개를 수집하고 품질을 분석했다. 계획보다 앞당겨 10-30 저녁에 끝냈다.
  - **10-31:** 결합 유형(4번)과 주제를 확정하고 제안서 초안을 작성했다(8절). **11-05까지:** 사용자가 HWP로 옮겨 참가신청서와 함께 제출한다.
- 프로토타입은 1차 결과 발표(11-10)부터 PPT 제출(11-16) 사이에 만든다. 이번 범위에는 포함하지 않는다.

## 2. 결정 사항

1. **제안 유형:** 1번(유성구 공공데이터 활용 정책 제안)을 기본으로 하고 **4번(환경)**을 결합한다(10-30 결정). 2번과 5번은 따로 노리지 않는다.
2. **유성구 공공데이터**는 유성구 제공 데이터(`YUSEONG_PROVIDED`)와 유성구 추출 데이터(`YUSEONG_EXTRACTED`)로 나눈다. 전국 표준데이터처럼 여러 기관 자료를 합친 데이터에서 행 단위 제공기관이 유성구로 확인된 부분은 유성구 제공 데이터로 본다. 확인하기 전까지는 `YUSEONG_EXTRACTED`로 임시 분류한다.
3. **제안서 원칙:** 유성구 제공 데이터를 적어도 하나 핵심 데이터로 쓴다.
4. **카탈로그의 한 행은 공식 포털에 등록된 항목 하나**다. 같은 내용이 파일과 API로 따로 등록되어 있으면 두 행으로 기록한다. 내용이 같다고 확신할 때만 `same_as`로 연결한다. 제3자 색인(GovAPI Atlas)은 행으로 만들지 않고 `found_via`에만 기록한다.
5. **상태:** 접근 상태(6개 값)와 `stale`(Y/N/UNKNOWN)을 서로 다른 컬럼으로 둔다. `verification.csv`는 시도할 때마다 행을 추가하는 기록이며, 기존 행은 수정하지 않는다. `datasets.csv`의 `access_status`는 가장 최근 시도의 결과와 같아야 한다.
6. **STALE 기준:** 실측한 `reference_date`가 있으면 그것으로, 없으면 `last_updated`로 판단한다. 기준 날짜가 확인 시점에서 2년 이상 지났으면 Y, 둘 다 모르면 UNKNOWN이다. 공공데이터포털의 `updated_at`은 등록 정보 수정일이라 실제 데이터 기준일보다 훨씬 최근일 수 있다(2026-10-30 대표 데이터셋 5개에서 확인, 사용자 승인으로 규칙 변경). `validate_catalog.py`가 이 규칙을 검사한다.
7. **조사 깊이:**
   - 유성구 제공 데이터는 공공데이터포털 목록조회 API로 **빠짐없이** 조사한다. 2026-10-30에 확인한 결과는 197개(파일 171개, 오픈API 26개)다.
   - 유성구 추출 데이터는 역할 ②~⑤마다 후보 5개 안팎에서 조사를 멈춘다.
8. **메타데이터 깊이:** 기본 항목은 모든 행에 채운다. 심화 항목(`key_columns`, `row_count`, `time_range`, `quality_notes`)은 대표 데이터셋에서만 실측한다. 다른 행은 공식 메타데이터에 값이 있을 때만 적고, 없으면 `UNKNOWN`으로 둔다. 확인하지 않은 값은 절대 추측해서 채우지 않는다.
9. **대표 데이터셋 역할:** ① 유성구 제공 데이터, ② 공간 결합의 기준(행정동 인구·경계·코드), ③ 3번 결합 후보(사회적 약자), ④ 4번 결합 후보(환경), ⑤ 분석 가치가 높은 유성구 추출 데이터(선택). 1일차가 끝나면 메인 세션이 역할별 후보 1~2개를 제안하고, 사용자가 승인하면 확정한다.
10. **실행 주체:** 포털 조사처럼 반복하는 작업은 herdr codex 워커가 맡는다. codex가 한도에 걸려 멈추면 상황을 보고하고 기다린다. 남은 작업을 Claude 워커나 메인 세션으로 옮기지 않는다.
11. **Git:** 로컬 저장소만 사용한다. `.env`, `data/`, `.venv/`, `*.hwp`는 커밋하지 않는다. 데이터의 무결성 정보(SHA-256, 바이트 수, 행 수)는 `verification.csv`에 기록한다.

## 3. 접근 정책 (계획서에서 의도적으로 벗어난 부분 포함)

- **요청 간격:** 모든 웹 요청 사이에 최소 3초를 둔다. 재귀적으로 수집하지 않는다. 필요한 목록 페이지와 상세 페이지만 요청한다.
- **User-Agent:** 처음에는 프로젝트 이름을 밝히는 User-Agent(`yuseong-data-catalog/0.1`)로 요청한다. 서버가 브라우저가 아니라는 이유만으로 거부하면(403, 빈 응답 등) 일반 브라우저 User-Agent로 바꿀 수 있다. 바꾼 경우 `verification.csv`의 `user_agent`를 `BROWSER`로 기록한다. **[사용자 승인으로 계획서에서 벗어난 부분]**
- **우회 금지:** 로그인, CAPTCHA, 429, IP 차단, 이용 승인 절차는 우회하지 않는다. 이런 응답을 받으면 `RESTRICTED` 또는 `FAILED`로 기록하고 보고한다.
- **유성구 홈페이지 `/bbs/`:** robots.txt는 검색엔진 봇 4종(Yeti, Daum, Daumoa, Googlebot)에게만 `/bbs/` 접근을 금지하고, `User-agent: *` 규칙은 없다. 사용자 결정에 따라 위의 간격 규칙과 User-Agent 규칙을 지키는 범위에서 **소량만** 스크립트로 접근한다. 통계 게시판 목록 1~2쪽과 필요한 첨부파일만 대상으로 한다. **[사용자 승인으로 계획서에서 벗어난 부분]**
- **인증키:** `.env`에서 읽는다(`DATA_API`, `KOSIS_API`, `SGIS_API`, `KMA_API`). 키 값은 출력하거나 로그, CSV, 커밋에 남기지 않는다. `evidence`에 URL을 적을 때는 `serviceKey`나 `authKey` 같은 인증 파라미터를 `***`로 가린다.
- **대용량 일괄 다운로드 금지:** 1일차에는 데이터 본문을 저장하지 않는다. 메타데이터, 문서, API 상태만 확인한다.

## 4. 산출물과 컬럼

컬럼 이름, 순서, 허용값의 단일 기준은 `scripts/validate_catalog.py`다. 아래 표는 각 컬럼의 의미만 설명한다.

### `data_catalog/portals.csv`

| 컬럼 | 의미 |
|---|---|
| portal_id | 짧은 코드. 아래 포털 코드표를 따른다. |
| name, url, operator | 포털 이름, 대표 URL, 운영 기관 |
| scope | 유성구 / 대전시 / 전국 |
| access_method | API, FILE, WEB 가운데 해당하는 값을 `;`로 이어 적는다. |
| auth_required | 필요한 인증. `NONE`, 환경변수 이름, `LOGIN`, `OTHER`, `UNKNOWN` |
| robots_note | robots.txt 확인 결과 요약 |
| surveyed_at | 조사일 (YYYY-MM-DD) |
| notes | 비고 |

**포털 코드표:** `datagokr`(공공데이터포털), `govapiatlas`(제3자 색인), `yuseong-bigdata`(유성구 데이터포털), `yuseong-bbs`(유성구 홈페이지 게시판: 분기별 통계, 통계연보), `daejeon-stat`(대전광역시 통계), `daejeon-openlab`(대전 빅데이터 오픈랩), `tashu`(타슈), `sgis`, `kosis`, `kma-data`(기상자료개방포털), `kma-apihub`(기상청 API허브), `airkorea`. 계획서 목록의 14번(소상공인 상가정보 API)은 공공데이터포털에 등록된 데이터셋이므로 포털 행을 따로 만들지 않는다. 새 포털을 추가할 때도 같은 형식의 코드를 쓴다.

### `data_catalog/datasets.csv`

| 컬럼 | 의미 |
|---|---|
| dataset_id | `<portal_id>:<원본 ID>` 형식. 예: `datagokr:15006814`, `kosis:<orgId>_<tblId>` |
| title, description | 공식 데이터명과 설명. 설명은 300자 이내로 자른다. |
| category | 공공데이터포털 16개 분류 가운데 하나 |
| provider | 원본 제공기관 이름 |
| provider_class | `YUSEONG_PROVIDED` / `YUSEONG_EXTRACTED` / `UNKNOWN` |
| portal | 공식 포털 코드. 제3자 색인 코드는 쓸 수 없다. |
| source_url | 공식 포털의 상세 페이지 URL |
| format | 제공 형식. 여러 개면 `;`로 잇는다. 오픈API는 `API;JSON;XML`처럼 적는다. |
| reference_date | 데이터 기준일. 공식 메타데이터에 기준일로 명시된 값만 적는다. 파일명 끝의 날짜로 추정하지 않는다. |
| last_updated | 공식 포털에 표시된 최종 수정일. 공공데이터포털에서는 목록조회 API의 `updated_at` 값을 쓴다. 이 값은 등록 정보의 수정일이어서 데이터 갱신일과 다를 수 있다. |
| spatial_unit | 공간 단위. 여러 개면 `;`로 잇는다. 공식 설명이나 메타데이터에 나온 컬럼으로만 판단한다. |
| auth_required | 호출이나 다운로드에 필요한 인증 |
| license | 공식 표기를 그대로 적는다. 예: `이용허락범위 제한 없음`, `공공누리 1유형` |
| yuseong_filter | 유성구 부분을 걸러내는 방법. 유성구 제공 데이터는 `전체`로 적는다. 다른 데이터는 문서에 근거해 `시군구명=유성구`처럼 적는다. 근거가 없으면 `UNKNOWN`이다. |
| access_status | 접근 상태 6개 값 가운데 하나. 최근 시도 결과와 같아야 한다. |
| stale | Y / N / UNKNOWN (2절 6번 기준) |
| same_as | 내용이 같은 다른 행의 dataset_id. 확신이 없으면 비운다. |
| found_via | `LIST_API`, `GOVAPIATLAS`, `PORTAL_BROWSE`, `PORTAL_SEARCH`, `USER_PROVIDED`. 여러 개면 `;`로 잇는다. |
| slot | 대표 데이터셋 역할 후보 번호 1~5. 여러 개면 `;`로 잇는다. 해당이 없으면 비운다. 유성구 제공 데이터에는 모두 `1`을 넣고, 다른 역할에도 맞으면 번호를 덧붙인다. |
| notes | 비고. 표준데이터 임시 분류, User-Agent 변경 같은 사항을 적는다. |
| key_columns, row_count, time_range, quality_notes | 심화 항목 (2절 8번) |

### `data_catalog/verification.csv`

| 컬럼 | 의미 |
|---|---|
| dataset_id | 대상 데이터셋 |
| attempted_at | 시도 시각. `YYYY-MM-DDTHH:MM:SS+09:00` 형식 |
| method | `DOCS`(문서·메타데이터 확인), `FILE_DOWNLOAD`, `API_CALL`, `MANUAL_DOWNLOAD` |
| result_status | 이번 시도로 판정한 접근 상태 |
| http_status | HTTP 상태 코드. 해당이 없으면 비운다. |
| user_agent | `PROJECT` / `BROWSER` / `NONE` |
| evidence | 실제로 요청한 URL(인증 파라미터는 가림)과 확인한 내용. 파일이면 SHA-256, 바이트 수, 행 수를 적는다. API면 결과 코드나 오류 코드를 적는다. |
| note | 비고 |

### 2일차 이후 산출물 (메인 세션)

`data/samples/`(커밋하지 않음), `docs/data_quality.md`, `docs/data_relationships.md`, `docs/research_candidates.md`, `README.md`

## 5. 통과 기준

**1일차 (issue 01)**

1. `.venv/bin/python scripts/validate_catalog.py` 실행 결과 오류가 0건이어야 한다.
2. `portal=datagokr`이고 `provider_class=YUSEONG_PROVIDED`인 행의 수가, 실행 시점에 목록조회 API(`org_cd=3670000`)가 돌려준 `matchCount`와 같아야 한다.
3. 모든 행에 `verification.csv` 기록이 있어야 한다. 1번 검사에 포함된다.
4. 역할 ②, ③, ④, ⑤마다 `slot` 후보가 하나 이상 있어야 한다.
5. `portals.csv`에 포털 코드표의 12개 포털이 모두 있어야 한다.
6. GovAPI Atlas에 올라온 유성구 오픈API 26개가 모두 목록조회 API 결과와 대조되어 `found_via`에 `GOVAPIATLAS`가 들어가 있어야 한다. 대조되지 않는 항목은 보고서에 따로 적는다.

**2일차**

1. 대표 데이터셋 3~5개가 `SAMPLE_OK` 상태이고, 무결성 정보가 기록되어 있어야 한다.
2. `docs/data_quality.md`에 데이터셋마다 품질표가 있어야 한다. 품질표 항목은 행 수, 열 수, 타입, 결측률, 중복률, 날짜 범위, 공간정보, 유성구 외 지역의 혼입 여부, 결합 키다.
3. 결합할 제안 유형(3번 또는 4번)이 결정되어 있어야 한다. (10-30 충족: 4번)

## 6. 아직 정하지 않은 항목

- ~~대표 데이터셋의 최종 선택~~: 10-30 승인 (15108901, 15154811, 15108946, 15098232, 15097270).
- ~~결합할 제안 유형~~: 10-30 **4번(환경)**으로 결정. 우선 후보는 docs/research_candidates.md의 후보 2.
- 원격 저장소의 공개 여부: 발표를 준비할 때 정한다.
- 추가 활용신청: `NEED_AUTH` 상태인 데이터셋을 모아서 사용자에게 한꺼번에 요청한다.
- SGIS 인증: `.env`의 `SGIS_API`에는 20자짜리 값 하나만 있는데, 인증에 두 값(서비스 ID와 보안 키)이 필요할 수 있다. 아직 확인하지 않았으며 2일차에 확인한다.

## 7. 확인된 사실 (2026-10-30)

- 목록조회 API의 `GET https://api.odcloud.kr/api/15077093/v1/dataset`는 `cond[org_cd::EQ]=3670000` 조건으로 걸러서 호출할 수 있다. 결과의 `matchCount`는 197이었다. 데이터 유형은 `list_type`이 DATA인 것이 171개, OPEN API인 것이 26개였다. `perPage=200`으로 호출하면 한 번에 모두 받을 수 있다. 응답 필드 가운데 `page_url`, `updated_at`, `new_category_nm`, `ext`, `swagger_json_url`을 쓸 수 있다. 다른 엔드포인트로 `standard-data-list`(표준데이터), `open-data-list`, `file-data-list`가 있다. 명세 원문은 `https://infuser.odcloud.kr/oas/docs?namespace=15077093/v1`에 있다.
- 데이터셋별 schema.org 메타데이터는 인증키 없이 받을 수 있다. 주소는 파일데이터가 `https://www.data.go.kr/catalog/<ID>/fileData.json`, 오픈API가 `https://www.data.go.kr/catalog/<ID>/openapi.json`이다. 응답에는 `license`, `dateModified`, `encodingFormat`, `description`이 들어 있다.
- 197개의 `updated_at`을 연도별로 세면 2026년 137개, 2025년 33개, 2022년 26개, 2023년 1개다. 2022년의 26개는 오픈API 26개로 보이며, 이 경우 모두 STALE 후보가 된다. 다만 오픈API 26개와 같은지는 아직 확인하지 않았다.
- robots.txt: 공공데이터포털은 Googlebot에게만 목록 페이지 등을 금지한다. 공식 목록조회 API가 있으므로 목록 페이지는 긁어 오지 않는다. GovAPI Atlas는 모든 봇의 접근을 허용한다.

## 8. 제안 주제 결정 (2026-10-31 grilling)

1. **정책 행동:** 간이측정기 설치 위치의 우선순위를 제시한다. 취약시설 알림은 2차 프로토타입의 확장 기능으로 둔다.
2. **측정 사각지대:** 대상 지점에서 가장 가까운 측정소까지의 거리가 r을 넘는 경우다. r=1·2·3km 민감도로 제시한다(공식 기준 미확인).
3. **대상 지점:** 배출사업장(15080486), 노인·장애인 복지시설(15154811, 위경도 맞바꿈), 운영 중인 초등학교(15159184, 유성구 42곳).
4. **입지 선정:** 탐욕적 최대 커버리지 방법으로 1~5대를 고른다. 설치 후보지는 학교와 복지시설이다. 가중치는 균등과 취약시설 2배를 비교한다.
5. **측정값의 역할:** 측정소 간 차이를 입증하는 근거로만 쓴다(2021 일별, 2026-10 시간별). 인구 데이터는 행정동 설명용이다.
6. **11-05 산출물:** `docs/proposal_draft.md`, `docs/figures/*.png`, `scripts/analyze_coverage.py`. HWP 이식은 사용자가 한다. 웹 프로토타입은 1차 통과 후 만든다.
7. **측정소 범위:** 대전 15곳과 세종 6곳의 공식 좌표(15073877)를 쓴다.
