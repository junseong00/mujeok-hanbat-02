<h1 align="center"><img src="dashboard/public/air.svg" width="42" height="38" alt=""> 유성에어 v4</h1>

<p align="center">
  <strong>대전광역시 유성구 미세먼지 측정망 점검 대시보드</strong><br>
  유성구 13개 행정동의 스마트시티 측정기 122대를 점검하고, 기기별 기록을 근거로 복구 요청과 시설 안내를 준비합니다.
</p>

<p align="center">
  <a href="#빠른-실행">빠른 실행</a> ·
  <a href="#점검-결과">점검 결과</a> ·
  <a href="#v3-둘러보기">v3 둘러보기</a> ·
  <a href="#상대동-점검-사례">상대동 점검 사례</a> ·
  <a href="#ai-통보문">AI 통보문</a> ·
  <a href="#학교와-복지시설-안내">시설 안내</a> ·
  <a href="#공공데이터-카탈로그">공공데이터 카탈로그</a>
</p>

[회차와 수집 원장](airv4/README.md) · [판정 및 시설 대조](analysis_v4/README.md) · [대시보드 사용법](dashboard/README.md) · [다음 할 일](docs/유성에어_v4_다음_할_일.md)

v4에서는 점검 회차별로 미갱신 히트맵과 공통 장애 후보를 확인하고, **요약·질문**에서 관련 측정기와 시설 기록을 열 수 있습니다. 통보문에 인용한 근거와 조치 이력은 당시의 회차 및 판정 버전과 함께 저장합니다.

> 이 문서의 화면 예시는 v3에서 촬영했습니다. v4의 판정과 시설 배정은 아래 점검 결과와 [변경 전후 검산](analysis_v4/README.md#판정-변경과-검산)을 참고하세요.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-dark.png">
  <img src="docs/images/dashboard-light.png" width="100%" alt="2차 점검 대시보드. 등록 측정기 122대 중 실효 58대, 이상 의심 64대이며 지도에 구즉동, 관평동, 상대동이 우선 점검 지역으로 표시됩니다.">
</picture>

<p align="center">
  <a href="docs/images/dashboard-light.png">라이트 모드</a> ·
  <a href="docs/images/dashboard-dark.png">다크 모드</a> ·
  <a href="docs/v3-design-brief.md">v3 디자인 명세와 레퍼런스</a> ·
  <a href="dashboard/README.md">사용 가이드</a> ·
  <a href="dashboard/">대시보드 소스 코드</a>
</p>

## 점검 결과

**실효 측정기가 1차 70대에서 2차 58대로 줄었습니다.** 구즉동과 관평동에 이어 상대동도 우선 점검 지역에 포함됐습니다. 아래 표는 저장소에 보관된 두 회차를 v4 규칙으로 다시 집계한 결과입니다. 오른쪽 위 날짜에서 점검 회차를 선택하세요.

| 점검 기간 (한국 시각) | 등록 | 실효 | 이상 의심 | 우선 점검 지역 |
| --- | ---: | ---: | ---: | --- |
| 1차 · 2026.10.31 05:05 ~ 11.01 04:55 | 122대 | 70대 | 52대 | 구즉동, 관평동 |
| 2차 · 2026.11.03 17:21 ~ 11.04 17:17 | 122대 | 58대 | 64대 | 구즉동, 관평동, **상대동** |

- **실효 측정기**는 점검 기간에 측정시각이 갱신됐고 이상 의심 기준에 해당하지 않은 기기입니다. 실효 측정기가 1대 이하인 동은 우선 점검 지역으로 표시합니다.
- **이상 의심**은 현장 확인이 필요하다는 뜻입니다. 2차 이상 의심 **64대** 중 1대가 두 유형에 해당해 유형 합계는 **65건**입니다. 관평동 `…0110`은 PM10 양수 고유 관측이 1회여서 무보고를 유지하고 0 고착은 보류했습니다.

[대전 스마트시티 데이터허브 수집 자료](data/samples/djhub/) · [기기 판정 기준](analysis_v4/diagnosis.py) · [대시보드 집계 코드](dashboard/integrate.py)

## v3 둘러보기

**Blue Contour & Soft Glass** 디자인을 적용했습니다. 사이드바에서 본문까지 하나의 등고선 배경이 이어집니다. 메뉴 뒤는 반투명하게 처리하고 지도와 차트는 불투명한 카드에 담았습니다. 사이드바 하단의 **다크 모드**를 켜면 지도와 차트도 함께 바뀝니다.

**점검 필요 지역** 카드를 펼쳐 보세요. 2차 점검에서 구즉동은 9대 중 0대, 관평동은 9대 중 1대, 상대동은 5대 중 1대가 실효 기기입니다. **상대동**을 누르면 5대 각각의 판정과 마지막 측정시각을 볼 수 있습니다.

![2차 점검의 실효 측정기 수. 구즉동은 등록 9대 중 0대, 관평동은 9대 중 1대, 상대동은 5대 중 1대입니다.](docs/images/district-breakdown.png)

<table>
  <tr>
    <th width="58%">우선 점검 지역 순서 편집</th>
    <th width="42%">점검표 내보내기</th>
  </tr>
  <tr>
    <td><img src="docs/images/priority-order.png" alt="순서 편집에서 상대동을 맨 위로 옮긴 예시"></td>
    <td><img src="docs/images/export-options.png" alt="2차 점검표 내보내기 메뉴. 전체 122대, 이상 의심 64대, 우선 점검 지역 23대 중 선택"></td>
  </tr>
</table>

- **점검 순서 정하기** — 왼쪽 손잡이를 끌거나 **순서 편집**에서 화살표를 누르세요. 순서는 현재 브라우저에 회차별로 저장됩니다. 드래그 중에는 `Esc`로 취소할 수 있습니다.
- **점검표 받기** — **점검표 내보내기**를 누르면 전체 기기의 CSV를 받습니다. 옆 화살표에서 **우선 점검 지역**을 선택하면 2차 기준 세 동의 등록 기기 23대만 포함됩니다.
- **기록 복원하기** — 조치 이력을 삭제했다면 알림에서 **되돌리기**를 누르세요. 알림을 닫은 뒤에도 **조치 이력 → 휴지통 → 복원**으로 기록을 되살릴 수 있습니다.

[키보드 조작과 동작 줄이기](dashboard/README.md#화면-조작-방법) · [화면별 기능](dashboard/README.md#화면-둘러보기) · [빌드 및 화면 테스트](dashboard/README.md#화면과-기능-테스트)

## 상대동 점검 사례

**보고율이 87.1%인 기기를 왜 점검해야 할까요?** 2차 점검 지도에서 **상대동**을 누른 뒤 **측정기 점검 → 신규**를 선택하면 이번에 처음 이상이 의심된 기기 한 대가 남습니다.

<table>
  <tr>
    <th width="59%">상대동의 측정망 변화</th>
    <th width="41%">기기별 측정 기록</th>
  </tr>
  <tr>
    <td valign="top"><img src="docs/images/district.png" alt="상대동의 실효 측정기가 2대에서 1대로 줄면서 우선 점검 지역에 새로 포함된 화면"></td>
    <td valign="top"><img src="docs/images/sensor.png" alt="간헐 보고로 판정된 기기의 측정 기록. 갱신 구간 242개, 유효 구간 278개, 최장 무갱신 170분"></td>
  </tr>
</table>

이 기기는 유효한 수집 구간 278개 중 242개에서 측정시각이 바뀌었습니다. 하지만 **최장 170분 동안 같은 측정시각이 반복**됐습니다. [기기 판정 기준](analysis_v4/diagnosis.py)에 따라 보고율이 50% 이상이어도 30분 이상 연속으로 갱신이 멈추면 **간헐 보고**로 분류합니다.

## AI 통보문

상대동 기기 상세 화면에서 **점검 건 열기 → 원인 확인·복구 요청**을 선택하고 담당자 메모를 입력합니다. 아래 예시에서는 로컬 모델 **Qwen3.6-35B-A3B**가 통신 상태 확인과 조치 일정 회신을 요청하는 문단을 작성했습니다. [서버](dashboard/server.py)는 점검 기록에서 기기 ID와 판정, 보고율 **87.1%**, 최장 무갱신 **170분**을 가져와 초안에 넣고 편집 후에도 다시 대조합니다.

![상대동 측정기 한 대의 복구 요청 통보문. 왼쪽에는 점검 대상과 담당자 메모, 오른쪽에는 AI 초안과 근거 대조 결과가 표시됩니다.](docs/images/notice.png)

- **작성 취소**를 누르면 응답 대기를 끝내고 메모와 기존 문안을 유지합니다.
- 초안이 검증을 통과하지 못하면 한 번 더 작성합니다. 다시 실패하거나 모델이 응답하지 않으면 **기본 양식**을 표시합니다.
- 담당자가 근거와 문안을 검토한 뒤 통보문(TXT)과 점검표(CSV)를 내려받거나 **조치 이력**에 저장할 수 있습니다. 외부로 자동 발송되지는 않습니다.

[통보문 검토와 저장](dashboard/README.md#통보문-검토와-저장) · [로컬 모델 설정](dashboard/README.md#로컬-모델-선택) · [통보문 회귀 테스트](dashboard/README.md#통보문-회귀-테스트)

## 학교와 복지시설 안내

**1차 점검 → 시설 안내 → 초등학교 → 관평동**을 선택하면 학교별로 가장 가까운 국가측정소와 점검 기간에 관측값이 있는 측정소를 비교할 수 있습니다.

![관평동 초등학교 4곳의 시설 안내표. 국가측정소까지의 직선거리, PM2.5 농도, 관측시각을 보여 줍니다.](docs/images/facilities.png)

대전용산초등학교에서 0.56 km 떨어진 **관평동 국가측정소**의 마지막 PM2.5 관측값은 2026년 11월 1일 04시 기준 **26 µg/m³**입니다. 학교에 안내할 때는 측정소명과 관측시각을 함께 적습니다. 2차 기간에는 저장된 [한국환경공단 에어코리아 관측 자료](data/samples/airkorea/)가 없어 1차 수치를 대신 쓰지 않습니다.

## 빠른 실행

Linux에서 Node.js, npm, uv를 준비합니다. [2026년 7월 1일 행정경계 원본](https://raw.githubusercontent.com/vuski/admdongkor/master/ver20260701/HangJeongDong_ver20260701.geojson)을 내려받아 `dashboard/var/admin.geojson`에 두거나 `AIR_BOUNDARY`에 원본의 절대 경로를 지정하세요. [경계 버전과 해시](analysis_v4/README.md#재현과-입력-검증)를 확인한 뒤 저장소 최상위 폴더에서 실행합니다. 저장된 두 회차를 재현하는 데 API 키는 필요하지 않습니다. 로컬 모델 없이도 기본 양식으로 통보문을 작성할 수 있습니다.

```bash
cd dashboard
uv venv .venv --python 3.11
uv pip install --python .venv/bin/python --link-mode copy -r requirements.txt
npm ci
npm run data
npm run build
npm start
```

실행 후 [로컬 대시보드](http://localhost:8176)를 엽니다. VS Code로 원격 서버에 접속했다면 **포트 → 포트 전달**에서 `8176`를 추가하고 표시된 로컬 주소를 엽니다. [다른 포트로 실행하기](dashboard/README.md#실행-방법)와 [로컬 AI 모델 연결하기](dashboard/README.md#로컬-모델-선택)는 사용 가이드에서 확인하세요.

## 공공데이터 카탈로그

**무적한밭2호기**는 대전광역시 유성구와 국립한밭대학교가 공동 주최한 **2026학년도 전국 대학(원)생 빅데이터 분석 경진대회**를 준비하며 유성구 관련 공공데이터를 공식 출처별로 정리했습니다. 대표 데이터셋의 품질과 결합 가능성을 검토한 뒤 미세먼지 측정망을 분석했습니다.

| 자료 | 내용 |
| --- | --- |
| [포털 목록](data_catalog/portals.csv) · [데이터셋 목록](data_catalog/datasets.csv) | 포털 13곳, 데이터셋 205개(유성구 제공 197개, 유성구 추출 8개) |
| [검증 이력](data_catalog/verification.csv) | 문서 확인, API 호출, 파일 다운로드를 시도할 때마다 추가한 기록 |
| [품질 분석](docs/data_quality.md) · [분석 원자료](docs/generated/profile.md) | 대표 데이터셋 5개의 품질과 스크립트 실행 결과 |
| [데이터 관계](docs/data_relationships.md) · [연구 주제 후보](docs/research_candidates.md) | 데이터셋을 연결할 수 있는 키와 활용 주제 |
| [측정기 진단](docs/generated/sensors.md) · [입지 분석](docs/generated/coverage.md) | 1차 점검의 판정별 기기 수와 측정소의 지역 대표성 |
| [용어](CONTEXT.md) · [프로젝트 명세](.scratch/yuseong-data-catalog/spec.md) | 수집 범위, 결정 사항, 검증 기준 |

<details>
<summary><strong>카탈로그 갱신과 검증 방법</strong></summary>

저장소 최상위 폴더에서 실행합니다. 이미 받은 자료는 [data/](data/)에 있습니다. 갱신할 때만 인증키를 준비하세요.

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.txt
# 기존 설정은 유지합니다. 인증키는 편집기에서만 입력합니다.
if [ ! -e .env ]; then install -m 600 .env.example .env; fi

.venv/bin/python scripts/sweep_datagokr.py            # 유성구 제공 데이터 목록과 메타데이터 갱신 (약 11분)
.venv/bin/python -I scripts/fetch_samples.py          # 대표 데이터셋 원본을 data/samples/ 에 다시 받음 (저장소에 이미 있으므로 갱신할 때만)
.venv/bin/python -I scripts/profile_samples.py > docs/generated/profile.md
.venv/bin/python scripts/validate_catalog.py          # 카탈로그 규칙 검사 (--selftest 로 검사기 자체 확인)
```

- **목록 수집** — 공공데이터포털 목록조회서비스(15077093) API를 제공기관코드 `3670000`으로 걸러서 호출합니다. 데이터셋마다 schema.org 메타데이터(`/catalog/<ID>/fileData.json` 또는 `openapi.json`)를 받아 기록합니다.
- **파일 다운로드** — 공공데이터포털 상세 페이지의 공식 절차에 따라 다운로드 정보를 요청하고 호출 한도를 확인합니다. CAPTCHA가 필요하면 `RESTRICTED`로 기록하고 멈춥니다.
- **인증키 관리** — 키는 `.env`에서 읽으며 출력하거나 로그·CSV·커밋에 남기지 않습니다. 기록에 남는 URL에서는 키를 `***`로 가립니다.
- **요청 간격** — 요청 사이에 3초 이상 간격을 두고 재귀적으로 수집하지 않습니다. User-Agent는 `yuseong-data-catalog/0.1`을 씁니다. 자세한 접근 정책은 프로젝트 명세 3절에 있습니다.
- **원본 보존** — 팀원이 같은 자료로 작업하도록 원본을 그대로 보관하고 SHA-256, 바이트 수, 행 수를 `verification.csv`에 기록합니다.

</details>

### 데이터와 지도 출처

- **측정 자료** — 대전 스마트시티 데이터허브의 간이측정기 기록, 한국환경공단 에어코리아의 대기오염정보·측정소정보(공공누리 제3유형, 출처표시·변경금지).
- **시설** — 유성구 노인·장애인 복지시설 현황과 한국교육시설안전원 초중등학교위치. v4에서는 기존 배정과 원본 행정경계에 따른 좌표 기준 동을 대조합니다. 130건 중 11건은 두 결과가 달라 담당자 확인이 필요합니다.
- **지도** — 통계청 SGIS 행정동 경계(공공누리 제1유형)를 정리한 [vuski/admdongkor](https://github.com/vuski/admdongkor)의 2026년 7월 1일판을 단순화했습니다. 배경 지도는 OpenFreeMap, OpenMapTiles, OpenStreetMap 기여자(ODbL)의 자료를 사용합니다.
