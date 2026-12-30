"""대전 스마트시티 데이터허브 최신 단면. 운영 경로와 요청 대상은 고정한다."""

import datetime as dt
import fcntl
import http.client
import json
import math
import os
import sqlite3
import stat
import subprocess
import sys
import time
from contextlib import closing, contextmanager
from urllib.parse import quote, unquote

from . import ROOT, VAR, now
from . import ledger

LIVE = VAR / "live"
STOP_CODES = {"20", "22", "30", "31", "32"}
MAX_BYTES = 4 * 1024 * 1024


def log(message):
    print(now().isoformat(), message, flush=True)


@contextmanager
def exclusive(directory):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / "collector.lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def credential(path=ROOT / ".env"):
    value = os.getenv("DJ_HUB_API", "").strip()
    if not value:
        try:
            meta = path.lstat()
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
                return None, "private_env_required"
            for line in path.read_text(encoding="utf-8").splitlines():
                name, _, val = line.partition("=")
                if name.strip() == "DJ_HUB_API":
                    value = val.strip().strip("\"'").strip()
                    break
        except (OSError, UnicodeError):
            return None, "missing_key"
    if not value or value in ("...", "…", "***") or not value.isascii() or any(c.isspace() for c in value):
        return None, "missing_key"
    return value, "ready"


def request(key):
    # 인코딩된 키와 원래 키를 모두 한 번만 인코딩한다. 리다이렉트·프록시·URL 로그 없음.
    query = quote(unquote(key), safe="")
    conn = http.client.HTTPSConnection("challenge.daejeon.go.kr", timeout=60)
    try:
        conn.request("GET", f"/restapi/openapi/finedust/la?serviceKey={query}&pageNo=1&numOfRows=1000",
                     headers={"User-Agent": "yuseong-data-catalog/0.1"})
        with conn.getresponse() as reply:
            return reply.status, reply.read(MAX_BYTES + 1)
    finally:
        conn.close()


def validated(raw, key=None):
    if len(raw) > MAX_BYTES:
        raise ValueError("too_large")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("not_object")
    code = str(data.get("resultCode"))
    if code in STOP_CODES:
        raise PermissionError(code)
    if code != "00":
        raise ValueError("api_error")
    if key:
        # 성공 응답의 임의 필드에 키가 되돌아온 경우에도 원문 전체를 폐기한다.
        decoded = unquote(json.dumps(data, ensure_ascii=False))
        if key in decoded or unquote(key) in decoded or "servicekey" in decoded.lower():
            raise ValueError("credential_echo")
    rows = data.get("resultList")
    if (not isinstance(rows, list) or not rows or int(data["totalCount"]) != len(rows)
            or int(data["pageNo"]) != 1):
        raise ValueError("incomplete")
    ids = set()
    for row in rows:
        rid = row["resource_id"]
        if not isinstance(rid, str) or not rid.strip() or rid in ids:
            raise ValueError("bad_id")
        ids.add(rid)
        if not isinstance(row["neighborhood"], str) or not row["neighborhood"].strip():
            raise ValueError("bad_dong")
        stamp = dt.datetime.strptime(row["date"], "%Y-%m-%d %H:%M:%S")
        if stamp.isoformat(sep=" ") != row["date"]:
            raise ValueError("bad_date")
        for field in ("valuePm10", "valuePm25", "deviceStatus"):
            if type(row[field]) not in (float, int) or not math.isfinite(row[field]):
                raise ValueError("bad_number")
    return rows


def sample(db, scheduled, key, fetch=request, clock=now):
    ledger.reserve(db, scheduled, clock())
    result = {}
    try:
        status_code, raw = fetch(key)
        result.update(http=status_code, response=clock())
    except (OSError, http.client.HTTPException, ValueError) as exc:
        result.update(status="failed", detail=type(exc).__name__)
    else:
        if status_code in (401, 403, 429):
            result.update(status="stopped", detail=f"http_{status_code}")
        elif status_code != 200:
            result.update(status="failed", detail=f"http_{status_code}")
        else:
            try:
                rows = validated(raw, key)
            except PermissionError as exc:
                result.update(status="stopped", detail="api_" + exc.args[0])
            except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
                result.update(status="failed", detail="invalid_response")
            else:
                result.update(status="saved", raw=raw, rows=len(rows))
    try:
        ledger.finish(db, scheduled, clock(), **result)
    except sqlite3.Error:
        # 원문과 성공 표시는 함께 롤백된다. DB 쓰기 자체가 안 되면 재시작 때 interrupted로 남는다.
        log(f"slot={scheduled.isoformat()} status=storage_error")
        result.pop("raw", None)
        result.update(status="storage_error", detail="sqlite", rows=None)
        ledger.finish(db, scheduled, clock(), **result)
    return result["status"], result.get("detail")


def publish():
    # 회차 계산이 지연돼도 다음 수집을 막지 않게 한다. 성공 시에는 날짜 경계에서만 호출한다.
    try:
        return subprocess.run([sys.executable, "-B", "-m", "airv4", "auto"], cwd=ROOT,
                              timeout=150).returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def run(db):
    span = ledger.bounds(db)
    last_reason = None
    while not span:
        key, reason = credential()
        if key:
            ledger.begin(db, now())
            span = ledger.bounds(db)
        else:
            if reason != last_reason:
                log(f"waiting={reason} schedule=not_started")
                last_reason = reason
            time.sleep(15)

    start, stop = span
    ledger.restart(db, now())
    log(f"start={start.isoformat()} stop_exclusive={stop.isoformat()} step_seconds=300")
    published = None
    while True:
        key, reason = credential()
        at = now()
        before = ledger.next_slot(db)
        scheduled = ledger.advance(db, at, bool(key))
        if before != scheduled:
            log(f"skipped_from={before.isoformat()} until_exclusive={scheduled.isoformat()} key={reason}")
        if scheduled < stop and scheduled <= at:
            state, detail = sample(db, scheduled, key)
            log(f"slot={scheduled.isoformat()} status={state} detail={detail or '-'}")
            if state == "stopped":
                log("manual_restart_required")
                return 2

        at = now()
        if at >= stop or (at.date() != published and at.date() > start.date()):
            if publish():
                published = at.date()
            else:
                log("period_publish_failed")
                if at >= stop:
                    return 1
        if at >= stop:
            log("campaign_ended")
            return 0
        wake = min(ledger.next_slot(db), stop)
        time.sleep(max(0, min(300, (wake - now()).total_seconds())))


def main():
    os.umask(0o077)
    try:
        with exclusive(LIVE), closing(ledger.connect(LIVE, write=True)) as db:
            log(f"process_started pid={os.getpid()} device=CPU GPU=none")
            return run(db)
    except BlockingIOError:
        log("collector_already_running")
        return 3
    except KeyboardInterrupt:
        log("collector_interrupted")
        return 130
    except Exception as exc:
        log(f"collector_stopped error={type(exc).__name__}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
