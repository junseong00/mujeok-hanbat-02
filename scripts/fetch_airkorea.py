"""에어코리아 API로 측정소 좌표와 최근 측정값을 받아 data/samples/airkorea/ 에 JSON 으로 저장한다.

- 측정소 목록·좌표: 15073877 측정소정보 getMsrstnList (addr=대전, 세종)
- 시간별 측정값: 15073861 대기오염정보 getMsrstnAcctoRltmMesureDnsty (ver=1.3: pm25Grade1h 1시간 등급 포함)
결과는 verification.csv 에 API_CALL 로 남긴다. 키는 출력·기록하지 않는다.
사용법: .venv/bin/python -I scripts/fetch_airkorea.py [측정소명 ...]   (기본: 유성구 5곳 + 서구 정림동·월평동)
"""
import csv
import datetime as dt
import hashlib
import json
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "samples" / "airkorea"
BASE = "https://apis.data.go.kr/B552584"
DEFAULT_STATIONS = ["구성동", "노은동", "상대동(대전)", "관평동", "지족동", "정림동", "월평동"]
KEY = dict(l.rstrip("\n").split("=", 1) for l in (ROOT / ".env").open() if "=" in l)["DATA_API"]
last = 0.0


def now():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")


def log(dataset_id, status, http, evidence):
    with (ROOT / "data_catalog" / "verification.csv").open("a", encoding="utf-8", newline="") as f:
        csv.writer(f).writerow([dataset_id, now(), "API_CALL", status, http, "PROJECT", evidence, ""])


def call(dataset_id, path, params, out_name):
    global last
    time.sleep(max(0.0, 3.1 - (time.monotonic() - last)))
    shown = "&".join(f"{k}={v}" for k, v in params.items())
    try:
        r = requests.get(f"{BASE}/{path}", params={"serviceKey": KEY, "returnType": "json", **params},
                         headers={"User-Agent": "yuseong-data-catalog/0.1"}, timeout=60)
    except requests.RequestException:
        log(dataset_id, "FAILED", "", f"{BASE}/{path}?serviceKey=***&{shown}; request failed")
        return None
    finally:
        last = time.monotonic()
    try:
        body = r.json()["response"]["body"]
    except (ValueError, KeyError, TypeError):
        log(dataset_id, "FAILED", r.status_code, f"{BASE}/{path}?serviceKey=***&{shown}; {r.text[:120]}")
        return None
    OUT.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(body, ensure_ascii=False).encode()
    (OUT / out_name).write_bytes(raw)
    log(dataset_id, "SAMPLE_OK", r.status_code, f"{BASE}/{path}?serviceKey=***&{shown}; file={out_name}; "
        f"sha256={hashlib.sha256(raw).hexdigest()}; bytes={len(raw)}; rows={len(body['items'])}; totalCount={body['totalCount']}")
    print(out_name, r.status_code, len(body["items"]), "items", flush=True)
    return body


if __name__ == "__main__":
    # 사용법 추가: --term 3MONTH --all  → 대전·세종 전체 측정소의 3개월 시간별 자료(대표 반경 분석용)
    args = sys.argv[1:]
    term = args[args.index("--term") + 1] if "--term" in args else "MONTH"
    names = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--term")]
    stations = []
    for addr in ("대전", "세종"):
        body = call("datagokr:15073877", "MsrstnInfoInqireSvc/getMsrstnList",
                    {"numOfRows": 100, "pageNo": 1, "addr": addr}, f"stations_{addr}.json")
        stations += [it["stationName"] for it in (body or {}).get("items", [])]
    for name in (stations if "--all" in args else names or DEFAULT_STATIONS):
        body = call("datagokr:15073861", "ArpltnInforInqireSvc/getMsrstnAcctoRltmMesureDnsty",
                    {"numOfRows": 3000, "pageNo": 1, "stationName": name, "dataTerm": term, "ver": "1.3"},
                    f"{term.lower()}_{name}.json")
        if body and len(body["items"]) < body["totalCount"]:
            print(f"경고: {name} {len(body['items'])}/{body['totalCount']}건만 수신(페이지 제한)", flush=True)
