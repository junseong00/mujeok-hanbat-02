"""네트워크를 사용하지 않는 수집기·회차 전환 시험. 경로는 각 시험의 임시 DB로 한정한다."""

import datetime as dt
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from . import ROOT, STEP, collect, encode, ledger, parse, rounds
from .diagnose import analyze, changes

T = parse("2026-11-01T23:50")
KEY = "unit%2Btest%2Fonly%3D"


def row(rid, slot, dong="관평동"):
    return dict(resource_id=rid, date=(T + slot * STEP).strftime("%Y-%m-%d %H:%M:%S"),
                neighborhood=dong, valuePm10=12, valuePm25=10, deviceStatus=0)


def body(*rows, **extra):
    return encode(dict(resultCode="00", totalCount=len(rows), pageNo=1, resultList=rows, **extra))


class Collector(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("airv4.rounds.VAR", self.root))
        self.folder = self.root / "live"
        self.db = ledger.connect(self.folder, write=True)
        self.addCleanup(self.db.close)

    def sample(self, i, raw, http=200):
        t = T + STEP * i
        stamps = iter([t, t + dt.timedelta(seconds=2), t + dt.timedelta(seconds=3), t + dt.timedelta(seconds=4)])
        return collect.sample(self.db, t, KEY, lambda key: (http, raw), lambda: next(stamps))[0]

    def test_key_wait_and_lock(self):
        env = self.root / ".env"
        with patch.dict(os.environ, {"DJ_HUB_API": ""}):
            self.assertEqual(collect.credential(env), (None, "missing_key"))
            env.write_text(f"DJ_HUB_API={KEY}\n")
            env.chmod(0o644)
            self.assertEqual(collect.credential(env), (None, "private_env_required"))
            env.chmod(0o600)
            self.assertEqual(collect.credential(env), (KEY, "ready"))
        self.assertIsNone(ledger.report(self.db, T)["total"]["success_pct"])
        with collect.exclusive(self.folder), self.assertRaises(BlockingIOError):
            with collect.exclusive(self.folder):
                self.fail("중복 실행 허용")

    def test_loop_from_wait_to_publication(self):
        clock = [T - dt.timedelta(seconds=15)]
        calls = []
        fake_sample = collect.sample
        original_begin = ledger.begin

        def sleep(seconds):
            clock[0] += dt.timedelta(seconds=seconds)

        def sample(db, scheduled, key):
            calls.append(scheduled)
            return fake_sample(db, scheduled, key, lambda _: (200, body(row("A", len(calls) - 1))),
                               lambda: clock[0])

        def publish():
            list(rounds.automatic(clock[0]))
            return True

        with (patch("airv4.collect.now", lambda: clock[0]),
              patch("airv4.collect.time.sleep", sleep),
              patch("airv4.collect.credential", lambda: (KEY, "ready") if clock[0] >= T else (None, "missing_key")),
              patch("airv4.collect.sample", sample),
              patch("airv4.collect.publish", publish),
              patch("airv4.ledger.begin", lambda db, t: original_begin(db, t, 4 * STEP)),
              redirect_stdout(io.StringIO()) as captured):
            self.assertEqual(collect.run(self.db), 0)
        self.assertEqual(calls, [T + i * STEP for i in range(4)])
        self.assertEqual(ledger.bounds(self.db), (T, T + 4 * STEP))
        self.assertEqual(len(rounds.list_rounds("live")), 4)
        self.assertIn("schedule=not_started", captured.getvalue())
        self.assertNotIn(KEY, captured.getvalue())

    def test_plan_excludes_future_and_clips_at_four_weeks(self):
        ledger.begin(self.db, T)
        stop = T + dt.timedelta(weeks=4)
        self.assertEqual(ledger.report(self.db, T + STEP)["total"]["scheduled"], 2)
        self.assertEqual(ledger.advance(self.db, stop, False), stop)
        report = ledger.report(self.db, stop + STEP)
        self.assertEqual(report["total"]["scheduled"], 4 * 7 * 24 * 12)
        self.assertEqual(report["elapsed_sec"], 28 * 86400)
        self.assertEqual(report["total"]["saved"], 0)
        self.assertEqual(ledger.next_slot(self.db), stop)

    def test_request_encoding_no_redirect(self):
        with patch("airv4.collect.http.client.HTTPSConnection") as client:
            response = client.return_value.getresponse.return_value.__enter__.return_value
            response.status = 302
            response.read.return_value = b"redirect"
            for value in [KEY, "unit+test/only="]:
                self.assertEqual(collect.request(value), (302, b"redirect"))
                self.assertIn("serviceKey=" + KEY + "&", client.return_value.request.call_args.args[1])
            self.assertEqual(client.return_value.request.call_count, 2)

    def test_failed_response_and_secret_handling(self):
        ledger.begin(self.db, T)
        bad = [b"{}", b"<html>", body(), body(row("A", 0), row("A", 1)),
               body(row("A", 0), resultMsg="unit+test/only="),
               body(row("A", 0), resultMsg=KEY),
               body(row("A", 0)).replace(b'"totalCount":1', b'"totalCount":2')]
        for i, payload in enumerate(bad):
            self.assertEqual(self.sample(i, payload), "failed")
        for j, code in enumerate(sorted(collect.STOP_CODES), len(bad)):
            self.assertEqual(self.sample(j, encode(dict(resultCode=code, resultMsg=KEY))), "stopped")
        for k, http in enumerate((401, 403, 429), j + 1):
            self.assertEqual(self.sample(k, b"", http), "stopped")

        def outage(key):
            raise TimeoutError("url?serviceKey=" + key)
        t = T + STEP * (k + 1)
        with redirect_stdout(io.StringIO()) as captured:
            self.assertEqual(collect.sample(self.db, t, KEY, outage, lambda: t), ("failed", "TimeoutError"))
        slots = ledger.timeline(self.db, t)
        self.assertIsNone(slots[-1]["responded_at"])
        self.assertIsNotNone(slots[0]["responded_at"])
        self.assertEqual(self.db.execute("SELECT count(*) FROM raw").fetchone()[0], 0)
        for secret in (KEY, "unit+test/only="):
            self.assertNotIn(secret, captured.getvalue() + json.dumps(slots))
            self.assertNotIn(secret.encode(), (self.folder / "collection.sqlite3").read_bytes())

    def test_backoff_preserves_denominator_and_streak_after_restart(self):
        ledger.begin(self.db, T)
        for slot in range(3):
            self.assertEqual(self.sample(slot, b"bad"), "failed")
        ledger.restart(self.db, T + 3 * STEP)
        for i in (3, 4):
            self.assertEqual(ledger.advance(self.db, T + i * STEP, True), T + (i + 1) * STEP)
        self.assertEqual(ledger.advance(self.db, T + 5 * STEP, True), T + 5 * STEP)
        self.assertEqual(self.sample(5, body(row("A", 5))), "saved")
        self.assertIsNone(ledger.policy(self.db))
        ledger.advance(self.db, T + 6 * STEP, False)
        report = ledger.report(self.db, T + 6 * STEP)
        self.assertEqual(report["total"]["counts"], dict(saved=1, failed=3, backoff=2, no_key=1))
        self.assertEqual(report["total"]["longest_missing_min"], 25)
        self.assertEqual(report["daily"]["2026-11-01"]["missing_pct"], 100)
        self.assertEqual(report["daily"]["2026-11-02"]["success_pct"], 20)

    def test_crash_restart_and_no_overwrite(self):
        ledger.begin(self.db, T)
        self.sample(0, body(row("A", 0)))
        # 시험 자식 프로세스가 요청을 기록한 직후 종료된 상황을 재현한다.
        result = subprocess.run([sys.executable, "-B", "-c", """
from airv4 import ledger, parse
from pathlib import Path
import os, sys
db = ledger.connect(Path(sys.argv[1]), write=True)
t = parse(sys.argv[2])
ledger.reserve(db, t, t)
os._exit(9)
""", str(self.folder), (T + STEP).isoformat()], cwd=ROOT)
        self.assertEqual(result.returncode, 9)
        at = T + 4 * STEP
        self.assertEqual(ledger.report(self.db, at)["total"]["counts"],
                         {"saved": 1, "pending": 1, "unrecorded": 3})
        ledger.restart(self.db, at)
        self.assertEqual(ledger.advance(self.db, at, True), at)
        self.sample(4, body(row("A", 4)))
        with self.assertRaises(sqlite3.IntegrityError):
            self.sample(0, body(row("fake", 0)))
        with self.assertRaises(ValueError):
            ledger.finish(self.db, T, at, "failed")
        a = ledger.report(self.db, at)
        self.assertEqual(a["total"]["counts"], dict(saved=2, interrupted=1, missed=2))
        self.assertEqual((a["total"]["scheduled"], a["total"]["success_pct"]), (5, 40))
        self.assertEqual(a["total"]["longest_response_interval_sec"], 1200)
        self.assertEqual(a["total"]["longest_missing_min"], 15)
        self.assertEqual(a["latest"]["responded_at"], (at + dt.timedelta(seconds=2)).isoformat())
        self.assertEqual(self.db.execute("SELECT body FROM raw ORDER BY scheduled_at").fetchone()[0],
                         body(row("A", 0)))

    def test_storage_rollback(self):
        ledger.begin(self.db, T)
        self.db.execute("""CREATE TRIGGER disk_full BEFORE INSERT ON raw
                           BEGIN SELECT RAISE(ABORT, 'disk full'); END""")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(self.sample(0, body(row("A", 0))), "storage_error")
        self.assertEqual(ledger.report(self.db, T)["total"]["saved"], 0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM raw").fetchone()[0], 0)

    def test_auto_midnight_monday_and_past_lookup(self):
        ledger.begin(self.db, T, duration=4 * STEP)
        for i in (0, 1):
            self.sample(i, body(row("A", i), row("B", 0), row("C", i)))
        self.assertEqual(list(rounds.automatic(T + STEP)), [])
        first = list(rounds.automatic(T + 2 * STEP))
        self.assertEqual([s["uid"] for s in first], ["live-day-2026-11-01", "live-week-2026-10-26"])
        self.assertTrue(all(s["partial"] for s in first))
        for i in (2, 3):
            self.sample(i, body(row("A", 1), row("B", i), row("D", i)))
        at = T + 4 * STEP
        second = list(rounds.automatic(at))
        self.assertEqual([s["uid"] for s in second], ["live-day-2026-11-02", "live-week-2026-11-02"])
        self.assertEqual(list(rounds.automatic(at)), [])
        self.assertEqual(ledger.report(self.db, at)["total"]["scheduled"], 4)
        for before, after in zip(first, second):
            self.assertEqual(rounds.load(before["uid"]), before)
            self.assertEqual(after["previous_revision"], before["revision"])
            self.assertEqual(after["collection"]["saved"], 2)
            events = {c["id"]: c for c in after["changes"]}
            self.assertEqual({k: c["change"] for k, c in events.items()},
                             {"A": "신규", "B": "해제", "C": "등록 제외", "D": "신규 등록"})
            self.assertEqual(events["B"]["resumed_at"], after["start"])
            self.assertNotIn("field", events["B"])
        self.assertEqual(len(list(rounds.observations(first[0]))), 2)
        self.db.execute("UPDATE raw SET body=x'00' WHERE scheduled_at=?", (T.isoformat(),))
        self.db.commit()
        with self.assertRaises(ValueError):
            list(rounds.observations(first[0]))
        self.assertEqual(rounds.load(first[0]["uid"]), first[0])

    def test_outage_does_not_imply_registration_change(self):
        ledger.begin(self.db, T, duration=4 * STEP)
        self.sample(0, body(row("A", 0)))
        self.sample(1, body(row("A", 1)))
        self.assertEqual(list(rounds.automatic(T + 4 * STEP))[0]["effective"], 1)
        ledger.advance(self.db, T + 4 * STEP, False)
        empty = list(rounds.automatic(T + 4 * STEP))
        self.assertEqual(len(empty), 2)
        for s in empty:
            self.assertEqual((s["changes"], s["snaps"], s["collection"]["missing_pct"]), ([], 0, 100))


class PairedIntervals(unittest.TestCase):
    def test_incomplete_roster_stall_and_gap(self):
        frames = [
            (0, [row("A", 0), row("B", 0)]),
            (1, [row("A", 0), row("B", 0)]),
            (2, [row("A", 0)]),
            (3, [row("A", 3), row("B", 3)]),
            (6, [row("A", 6), row("B", 3)]),
            (10, [row("A", 10), row("B", 10), row("C", 10)]),
        ]
        s = analyze((T + i * STEP, rows) for i, rows in frames)
        self.assertEqual(s["intervals"], ["stalled", "unknown", "valid", "valid", "gap"])
        a, b, c = s["devices"]
        self.assertEqual((a["updates"], a["valid"]), (2, 2))
        self.assertEqual((b["valid"], b["updates"], b["silence"], b["flags"]), (1, 0, 15, ["무보고"]))
        self.assertIsNone(b["obs"][2])
        self.assertEqual((c["verdict"], c["rate"], c["flags"]), ("보류", None, []))
        self.assertEqual(changes(s, analyze([])), [])

    def test_timestamp_resumption_independent_of_clearance(self):
        s = analyze((T + i * STEP, [row("A", i), row("B", 0 if i < 7 else i)]) for i in range(8))
        b = s["devices"][1]
        self.assertEqual(b["resumed_at"], [s["end"]])
        self.assertEqual(b["flags"], ["저보고"])
        self.assertEqual(b["verdict"], "이상 의심")
