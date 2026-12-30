"""5분 예정표, 응답 시각, 저장한 원문을 같은 트랜잭션에서 연결한다."""

import datetime as dt
import sqlite3
from collections import Counter
from itertools import groupby

from . import STEP, digest, parse


def connect(directory, *, write=False):
    path = directory / "collection.sqlite3"
    if write:
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        db = sqlite3.connect(path, timeout=15)
        db.executescript("""
          CREATE TABLE IF NOT EXISTS campaign (
            id INTEGER PRIMARY KEY CHECK (id=1), start TEXT NOT NULL, stop TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS slots (
            scheduled_at TEXT PRIMARY KEY, requested_at TEXT, responded_at TEXT, finished_at TEXT,
            status TEXT NOT NULL, detail TEXT, http_code INTEGER, rows INTEGER, sha256 TEXT
          );
          CREATE TABLE IF NOT EXISTS raw (
            scheduled_at TEXT PRIMARY KEY REFERENCES slots(scheduled_at), body BLOB NOT NULL
          );
        """)
        db.execute("PRAGMA foreign_keys=ON")
    else:
        db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=15)
    db.row_factory = sqlite3.Row
    return db


def bounds(db):
    row = db.execute("SELECT start,stop FROM campaign").fetchone()
    return tuple(map(parse, row)) if row else None


def begin(db, start, duration=dt.timedelta(weeks=4)):
    with db:
        db.execute("INSERT INTO campaign VALUES(1,?,?)", (start.isoformat(), (start + duration).isoformat()))


def next_slot(db):
    last, = db.execute("SELECT MAX(scheduled_at) FROM slots").fetchone()
    return parse(last) + STEP if last else bounds(db)[0]


def reserve(db, scheduled, requested):
    with db:
        db.execute("INSERT INTO slots(scheduled_at,requested_at,status) VALUES(?,?,'pending')",
                   (scheduled.isoformat(), requested.isoformat()))


def finish(db, scheduled, ended, status, *, response=None, http=None, detail=None, raw=None, rows=None):
    key = scheduled.isoformat()
    if (status == "saved") != (raw is not None):
        raise ValueError("저장 상태와 원문이 일치하지 않습니다")
    with db:
        updated = db.execute("""UPDATE slots SET status=?,detail=?,responded_at=?,finished_at=?,
                              http_code=?,rows=?,sha256=? WHERE scheduled_at=? AND status='pending'""",
                             (status, detail, response and response.isoformat(), ended.isoformat(),
                              http, rows, digest(raw) if raw else None, key))
        if updated.rowcount != 1:
            raise ValueError("예약되지 않았거나 이미 완료한 예정 시각")
        if raw is not None:
            db.execute("INSERT INTO raw VALUES(?,?)", (key, raw))


def restart(db, at):
    # 이미 요청한 칸은 재요청하지 않는다. 직전 트랜잭션이 끝나지 않았다면 결과 미확인.
    with db:
        db.execute("UPDATE slots SET status='interrupted',finished_at=? WHERE status='pending'", (at.isoformat(),))


def policy(db):
    # backoff 중 재시작해도 마지막 실패로부터 15분을 기다린다.
    recent = db.execute("""SELECT scheduled_at,status FROM slots
                           WHERE requested_at IS NOT NULL ORDER BY scheduled_at DESC LIMIT 3""").fetchall()
    if len(recent) == 3 and all(r["status"] in ("failed", "storage_error", "interrupted") for r in recent):
        return parse(recent[0]["scheduled_at"]) + 3 * STEP
    return None


def advance(db, at, has_key):
    """과거 칸은 누락 처리한다. 최신값 API로 과거 시각을 보충하지 않는다."""
    scheduled, stop = next_slot(db), bounds(db)[1]
    retry = policy(db)
    with db:
        while scheduled < stop and scheduled <= at:
            if at - scheduled >= dt.timedelta(seconds=60):
                reason = "missed"
            elif not has_key:
                reason = "no_key"
            elif retry and scheduled < retry:
                reason = "backoff"
            else:
                break
            db.execute("INSERT INTO slots(scheduled_at,status,finished_at) VALUES(?,?,?)",
                       (scheduled.isoformat(), reason, at.isoformat()))
            scheduled += STEP
    return scheduled


def timeline(db, at):
    """진행 중인 분모에 미래 칸을 넣지 않는다. 종료 중 생긴 미기록 칸도 조회할 수 있다."""
    span = bounds(db)
    if not span:
        return []
    start, stop = span
    actual = {r["scheduled_at"]: dict(r) for r in db.execute("SELECT * FROM slots")}
    slots = []
    while start < stop and start <= at:
        key = start.isoformat()
        slots.append(actual.get(key, {"scheduled_at": key, "status": "unrecorded"}))
        start += STEP
    return slots


def stats(slots):
    counts = Counter(r["status"] for r in slots)
    n = len(slots)
    saved = counts["saved"]
    missing = n - saved - counts["pending"]
    gaps = [len(list(g)) for absent, g in groupby(slots, lambda r: r["status"] not in ("saved", "pending"))
            if absent]
    response_times = [parse(r["responded_at"]) for r in slots if r["status"] == "saved"]
    deltas = [(b - a).total_seconds() for a, b in zip(response_times, response_times[1:])]
    return dict(scheduled=n, saved=saved, missing=missing, counts=dict(counts),
                success_pct=round(100 * saved / n, 4) if n else None,
                missing_pct=round(100 * missing / n, 4) if n else None,
                longest_missing_min=max(gaps, default=0) * 5,
                longest_response_interval_sec=max(deltas, default=None))


def report(db, at):
    slots = timeline(db, at)
    span = bounds(db)
    return dict(as_of=at.isoformat(), start=span[0].isoformat() if span else None,
                stop=span[1].isoformat() if span else None,
                elapsed_sec=max(0, int((min(at, span[1]) - span[0]).total_seconds())) if span else 0,
                total=stats(slots),
                daily={day: stats(list(g)) for day, g in groupby(slots, lambda x: x["scheduled_at"][:10])},
                latest=slots[-1] if slots else None)
