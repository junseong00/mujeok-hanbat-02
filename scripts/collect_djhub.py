"""대전 스마트시티 데이터허브 미세먼지 측정기 최신값을 5분 간격으로 모은다(API는 최신 단면만 제공).

저장: data/samples/djhub/snapshots/YYYYmmdd_HHMM.json (응답 원문), 진행 로그: data/samples/djhub/collect.log
멈춤: 종료 시각 도달, 인증·한도 오류(resultCode 20·22·30·31·32), 또는 수동 종료.
일시 오류는 기록하고 다음 차례에 다시 시도한다. 연속 3회 실패하면 간격을 15분으로 늘린다.
실행: nohup .venv/bin/python -I scripts/collect_djhub.py 2026-11-04T23:59 > /dev/null 2>&1 &
"""
import datetime as dt
import hashlib
import json
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "samples" / "djhub" / "snapshots"
LOG = ROOT / "data" / "samples" / "djhub" / "collect.log"
URL = "https://challenge.daejeon.go.kr/restapi/openapi/finedust/la"
KST = dt.timezone(dt.timedelta(hours=9))
STOP_CODES = {"20", "22", "30", "31", "32"}  # 접근 거부·한도 초과·미등록 키 등


def log(msg):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now(KST).isoformat(timespec='seconds')} {msg}\n")


def main(end):
    key = dict(l.rstrip("\n").split("=", 1) for l in (ROOT / ".env").open() if "=" in l)["DJ_HUB_API"]
    OUT.mkdir(parents=True, exist_ok=True)
    interval, fails = 300, 0
    log(f"start end={end.isoformat()} interval={interval}s")
    while dt.datetime.now(KST) < end:
        t0 = time.monotonic()
        stamp = dt.datetime.now(KST).strftime("%Y%m%d_%H%M")
        try:
            # 키는 이미 URL 인코딩된 값이므로 params 로 넘기지 않고 그대로 붙인다(이중 인코딩 방지)
            r = requests.get(f"{URL}?serviceKey={key}&pageNo=1&numOfRows=1000", timeout=60,
                             headers={"User-Agent": "yuseong-data-catalog/0.1"})
            body = r.json()
            code = str(body.get("resultCode"))
            if code in STOP_CODES:
                log(f"STOP resultCode={code} {body.get('resultMsg')}")
                return
            if code != "00":
                raise ValueError(f"resultCode={code}")
            raw = r.content.replace(key.encode(), b"***")
            (OUT / f"{stamp}.json").write_bytes(raw)
            log(f"ok {stamp} rows={len(body.get('resultList', []))} sha256={hashlib.sha256(raw).hexdigest()[:16]}")
            fails, interval = 0, 300
        except (requests.RequestException, ValueError) as e:
            fails += 1
            log(f"fail {stamp} {type(e).__name__}: {str(e)[:80].replace(key, '***')} (연속 {fails})")
            if fails >= 3:
                interval = 900
        time.sleep(max(0.0, interval - (time.monotonic() - t0)))
    log("end reached")


if __name__ == "__main__":
    main(dt.datetime.fromisoformat(sys.argv[1]).replace(tzinfo=KST))
