# 유성에어 v4 수집과 회차 API

저장소 루트에서 `python3 -B -m airv4 history`로 기존 두 회차를 생성·검증한다.
`from airv4.rounds import load, list_rounds, observations`로 세션 2와 대시보드에서 읽을 수 있다.
`load("history-1")`, `load("history-2")`는 각각 1차와 2차의 dict를 반환한다.
`list_rounds("live")`는 시간순 UID 목록이며 기본 자료에 재생 시험을 섞지 않는다.
`observations(survey)`는 원문 해시를 확인하고 각 단면의 (수집시각, 대전 전체 resultList)를 순서대로 반환하는 반복자다. 시각은 KST aware datetime이다.

## 회차 형식

`var/{history,live,replay}/rounds/<uid>.json`은 UTF-8 JSON이다. 생성 후 같은 UID에 다른 내용을 덮어쓰지 않는다.

- `schema: 1`, `uid` (history-1, history-2, live-day-YYYY-MM-DD, live-week-월요일, replay-…), `revision` (revision 필드 제외 SHA-256), `source` (history/live/replay), `rule_version`, `period` (legacy/day/week/custom), `previous_uid`로 식별한다. 숫자 `round`는 v3 이력의 1, 2에만 부여한다. 이후 자료의 기본키는 UID다.
- `window.start` 이상 `window.end_exclusive` 미만, `start`, `end`는 실제 첫·끝 단면, `times`는 단면별 분석 시각이다. 모두 ISO 8601 KST이며 단면이 없으면 실제 양 끝은 null이다. `inputs`는 순서대로 `ref,sha256,stamp,scheduled_at,responded_at`을 담는다. `collection`은 수집 예정표를 아는 경우만 제공한다.
- `snaps,valid,stalled,gaps,unknown`은 단면 수와 인접 간격 수다. `intervals`는 `valid/stalled/gap/unknown` 문자열 배열이다. `registered,effective,suspect,undetermined`은 유성구 기기 수다.
- `devices`의 각 원소는 `id,dong,status,last,flags,valid,updates,rate,silence,positive,zero,codes,obs,verdict`를 가진다. v3와 같은 `obs[i]=[측정시각,PM2.5,PM10,기기상태]`이며 해당 단면에 없으면 null이다. 측정시각은 원문 KST 문자열이다. `codes`는 r(갱신), -(미갱신), x(제외)로 구성된다. 보고율은 0~1, 최장 무갱신은 분 단위다. 분모가 0이면 rate=null, verdict=보류다. 나머지 판정은 실효 또는 이상 의심이다.
- `changes`는 기기별 전회 대비 변화다. 현장 확인은 별도 기록으로 유지한다.

## 운영

점검과 조회 명령은 수집기를 시작하지 않는다. 루트에서 Python 3.11 이상으로 실행한다. 수집과 회차 생성에는 표준 라이브러리만 쓴다. v3 원래 판정 함수 대조 시험은 저장소의 pandas와 NumPy도 사용한다.

```bash
tmux list-sessions -F '#{session_name}' | grep -Fx yuseong-air-v4-collect
tail -n 8 var/live/collector.log
python3 -B -m airv4 status
python3 -B -m airv4 list live
```

세션이 있으면 다시 시작하지 않는다. `waiting=missing_key`이면 저장소 루트의 소유자 전용 `.env`(권한 600)에 `DJ_HUB_API` 항목이 필요하다. `private_env_required`는 파일 소유자나 권한을 확인하라는 뜻이다. 키는 채팅·명령행·Git에 두지 않는다. 대기 중인 프로세스는 15초마다 설정을 확인한다. tmux에 전달된 환경변수도 지원한다. 세션이 없고 수집을 시작하거나 재개할 때만 `bash scripts/start_v4.sh`를 사용한다. 서버 재부팅 후에도 같은 명령으로 기존 예정표에서 이어간다. 실행 위치는 v4 루트, 장비는 CPU, 로그는 `var/live/collector.log`로 고정했다.

첫 키 확인 시각부터 28일간 5분 간격으로 예정한다. 종료 시각은 제외한다. 키 대기 중에는 예정 0회이고 저장률은 null이다. 실제 요청을 시작한 뒤의 중단과 누락은 예정표에서 지우지 않는다. 허브는 최신값만 제공하므로 60초 이상 지난 차례를 소급 수집하지 않는다. 연결 제한 시간은 60초다. 연속 3회 실패 시 다음 요청까지 15분을 두고 건너뛴 2회는 예정 분모에 남긴다. HTTP 401·403·429, 허브 20·22·30·31·32는 요청을 멈춘다. 인증과 한도를 확인한 뒤 중단된 세션만 재개한다. 28일을 채우면 종료하며 같은 DB를 다시 열어도 기간을 연장하거나 초기화하지 않는다.

`var/live/collection.sqlite3`의 `campaign`은 시작과 종료, `slots`는 예정 시각을 기본키로 실제 요청·응답·처리 종료 시각과 결과를 기록한다. `raw.body`는 원문 바이트이며 같은 예정 시각으로 연결한다. `resultCode=00`, 페이지·전체 행 수, ID 중복, 측정시각·수치 형식, 키 노출 여부를 확인하고 원문과 성공 상태를 한 트랜잭션으로 저장한다. 중복 요청 예약이나 저장된 원문 교체는 허용하지 않는다. `ref`의 #raw/ 다음 값은 이 기본키다.

| slots.status | 집계 기준 |
| --- | --- |
| saved | 정상 응답 저장 완료. 허브 미갱신도 원문 저장은 성공 |
| failed / storage_error | 요청·응답 검증 실패 / 저장 실패 |
| stopped / no_key | 인증·한도 중단 / 시작 후 키 없음 |
| pending / interrupted | 요청 중 / 다음 시작 시 결과 미확인으로 확정 |
| backoff / missed | 연속 실패 후 건너뜀 / 수집기 중단 등으로 요청 기한 경과 |
| unrecorded | 조회 시 예정표상 이미 지났으나 기록이 없는 차례. 수집기 재개 시 확정 |

`status`의 `total`과 KST 예정일별 `daily`에서 `scheduled`는 현재까지 예정된 수, `success_pct`는 saved ÷ scheduled × 100, `missing_pct`는 (scheduled − saved − pending) ÷ scheduled × 100이다. 응답 대기 중에는 합이 100% 미만일 수 있다. `longest_missing_min`은 연속 누락 횟수 × 5분, `longest_response_interval_sec`는 저장에 성공한 인접 응답 시각 차이의 최댓값(초)이다. 양끝에 성공이 없는 경우에도 전자는 산출할 수 있다. 보관·재생 자료에는 원래 예정표가 없어 성공률을 계산하지 않는다.

## 기간, 결측과 상태 추적

수집기가 KST 날짜 경계를 넘거나 재개·종료할 때 `python3 -B -m airv4 auto`로 마감된 일·주(월요일 시작)를 발행한다. 예정 시각으로 기간을 나누고 단면 간격은 실제 응답 시각으로 비교한다. 첫날·마지막 날 등 온전하지 않은 기간은 `partial=true`다. 저장 0건인 마감 회차에는 등록 변화를 만들지 않는다. 보관 자료와 재생 자료는 v3 파일명의 분 단위 수집시각을 사용하며 예정·응답 시각은 null이다.

`v3-3e1967f-pairs-v1`은 v3 임계값을 유지한다. 15분 초과 수집 공백(gap)은 무갱신 누적을 끊는다. 대전 전체 같은 명부에서 전부 미갱신이면 stalled로 건너뛰고 누적을 유지한다. 비교할 수 없는 시간 순서 또는 명부 변화만 있고 공통 ID의 갱신이 없으면 unknown으로 누적을 끊는다. 나머지 유효 간격 중 해당 기기가 양쪽 단면에 모두 있는 간격만 보고율 분모로 센다. 한쪽에 기기가 없을 때는 무갱신을 누적하지 않는다. 유효 간격이 없으면 보류하고, 유효 간격에서 갱신이 0회면 무보고다. `positive`와 `zero`는 같은 기기·측정시각을 한 번만 세어 계산한 PM10 양수 관측 수와 그중 PM2.5가 0인 수다. 최소 표본 규칙의 변경은 별도 분석 버전에서 처리한다.

같은 주기·출처의 직전 회차를 `previous_uid,previous_revision`으로 고정한다. 유성구 마지막 전체 명부의 ID로 신규 등록과 등록 제외를 판단한다. 이는 관측된 명부 차이이며 철거를 확정하지 않는다. 공통 ID의 이상 의심은 신규·지속·해제·실효 유지·비교 보류로 구분한다. `changes[].resumed_at`은 직전 무보고 또는 마지막 30분 이상 무갱신 뒤 더 늦은 측정시각이 처음 보인 단면 시각이다. 같은 회차에서 30분 이상 미갱신 뒤 관측된 갱신은 `devices[].resumed_at` 배열에 둔다. 갱신 재관측, 이상 의심 해제, 현장 복구 확인은 각각 독립적이다.

`python3 -B -m airv4 track history A2AAAA0000000110`으로 기기별 이력을 읽는다. 실제 점검 근거가 있을 때만 `python3 -B -m airv4 confirm <uid> <기기ID> <KST확인시각> <점검기록번호>`로 현장 복구 확인을 남긴다. `var/<source>/field/<uid>/`에서 동일 근거를 중복 없이 보존하고 회차와 조치 이력 DB는 바꾸지 않는다. `airv4.track.confirmations(uid)`로 확인한다.

## 재현과 시험

```bash
python3 -B -m airv4 history
python3 -B -m airv4 show history-2 --verify
python3 -B -m airv4 replay 2026-11-04T17:22 2026-11-05T00:00
python3 -B -m unittest -v airv4.test_history airv4.test_collect
```

`history.json`은 v3의 1·2차 기간과 원본 목록 해시를 고정한다. 회귀 시험은 원래 `scripts/analyze_sensors.py`의 `classify`로 전 기기를 비교한다. 실효 70대·58대 검사는 이 시험에서만 수행한다. `show`에 `--full`을 붙이면 저장된 판정과 기기별 근거를 출력한다. `replay`는 기존 단면을 선택하며 새 API 요청을 하지 않는다. 비교하려면 앞선 재생 회차를 `--previous <uid>`로 지정한다. 시험 코드의 통신·중단·복구·기간 경계 사례는 모두 임시 저장소만 쓴다.
