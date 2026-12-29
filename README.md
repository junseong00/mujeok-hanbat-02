# 유성구 공공데이터 카탈로그

2026학년도 전국 대학(원)생 빅데이터 분석 경진대회(대전광역시 유성구·국립한밭대학교 공동 주최)의 평가제안서를 준비하는 저장소입니다. 유성구와 관련된 공공데이터를 공식 출처 기준으로 정리하고, 대표 데이터셋을 실제로 수집해서 품질을 확인합니다. 제안서 마감은 2026-11-05입니다.

- 용어: [CONTEXT.md](CONTEXT.md)
- 결정 사항과 통과 기준: [.scratch/yuseong-data-catalog/spec.md](.scratch/yuseong-data-catalog/spec.md)

## 유성에어 v2 · 미세먼지 측정망 점검 대시보드

유성구 담당자가 행정동별로 측정 정보가 부족한 곳을 찾고, 기기별 기록을 확인해 복구 요청이나 시설 안내를 준비하는 웹앱입니다. 점검표를 CSV로 내려받고 검토한 통보문과 담당자 메모를 조치 이력에 남길 수 있습니다.

[v2 변경 사항](yuseong-air/README.md#v2에서-달라진-점) · [대시보드 실행 방법](yuseong-air/README.md#실행-방법) · [지표 읽는 법](yuseong-air/README.md#지표-읽는-법) · [이용 시나리오](yuseong-air/README.md#이용-시나리오)

요약 카드를 누르면 행정동별 분포가 펼쳐집니다. 우선 점검 지역은 드래그하거나 **순서 편집**에서 정렬할 수 있습니다. 기본 포트는 `8174`입니다.

처음에는 **2차 점검 → 우선 점검 지역 → 구즉동**을 열어 보세요. 등록 측정기가 있어도 실효 기기가 없는 이유를 확인하고, 점검 근거가 통보문에 어떻게 반영되는지 살펴볼 수 있습니다.

## 결과물

| 경로 | 내용 |
|---|---|
| `data_catalog/portals.csv` | 조사한 포털 12곳 |
| `data_catalog/datasets.csv` | 데이터셋 카탈로그. 유성구 제공 데이터 197개와 유성구 추출 데이터 3개 |
| `data_catalog/verification.csv` | 문서 확인, API 호출, 파일 다운로드를 시도한 기록(행 추가만 함) |
| `docs/data_quality.md` | 대표 데이터셋 5개의 품질 분석 |
| `docs/data_relationships.md` | 데이터셋 사이의 결합 키와 결합 가능한 조합 |
| `docs/research_candidates.md` | 연구 주제 후보 |
| `docs/generated/profile.md` | 품질 분석 스크립트가 출력한 원자료 |

## 실행 방법

아래 명령은 공공데이터 카탈로그를 갱신할 때 사용합니다. 대시보드는 [유성에어 실행 방법](yuseong-air/README.md#실행-방법)을 따라 주세요.

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.txt
cp .env.example .env   # 인증키 입력. .env 는 커밋하지 않습니다.

.venv/bin/python scripts/sweep_datagokr.py            # 유성구 제공 데이터 목록과 메타데이터 갱신 (약 11분)
.venv/bin/python -I scripts/fetch_samples.py          # 대표 데이터셋 원본을 data/samples/ 에 다시 받음 (저장소에 이미 있으므로 갱신할 때만)
.venv/bin/python -I scripts/profile_samples.py > docs/generated/profile.md
.venv/bin/python scripts/validate_catalog.py          # 카탈로그 규칙 검사 (--selftest 로 검사기 자체 확인)
```

## 데이터를 받는 방식

- **유성구 제공 데이터 목록:** 공공데이터포털 목록조회서비스(15077093) API를 제공기관코드 `3670000`으로 걸러서 호출합니다. 데이터셋마다 schema.org 메타데이터(`/catalog/<ID>/fileData.json` 또는 `openapi.json`)를 받아 기록합니다.
- **파일 데이터:** 공공데이터포털 상세 페이지가 쓰는 공식 다운로드 절차를 그대로 따릅니다. 다운로드 정보를 요청하고, 호출 한도를 확인한 뒤, 파일을 받습니다. 한도 확인 단계에서 CAPTCHA가 요구되면 우회하지 않고 `RESTRICTED`로 기록한 뒤 멈춥니다.
- **오픈API:** `.env`의 키로 호출합니다. 키는 출력하거나 로그·CSV·커밋에 남기지 않으며, 기록에 남는 URL에서는 `***`로 가립니다.
- **요청 예절:** 모든 요청 사이에 3초 이상 간격을 두고, 재귀적으로 수집하지 않습니다. User-Agent는 `yuseong-data-catalog/0.1`을 씁니다. 자세한 접근 정책은 spec 3절에 있습니다.
- **저장:** 팀원이 같은 자료로 작업하도록 원본 데이터(`data/`)를 비공개 저장소에 함께 커밋합니다. 원본은 수정하지 않으며, SHA-256, 바이트 수, 행 수를 `verification.csv`에 기록해서 같은 파일인지 확인할 수 있게 합니다. 에어코리아 자료(한국환경공단)는 공공누리 제3유형(출처표시, 변경금지)이므로, 저장소를 공개로 바꾸기 전에 이용 조건을 다시 확인합니다.
