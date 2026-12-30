"""보관 자료에만 적용하는 v3 회귀 기준. 새 회차에서 70·58을 검사하지 않는다."""

import datetime as dt
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from scripts import analyze_sensors as az

from . import encode, parse, rounds
from .diagnose import YUSEONG
from .track import confirm, track


class History(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp, patch("airv4.rounds.VAR", Path(tmp)):
            cls.surveys = list(rounds.history())

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("airv4.rounds.VAR", root))
        self.enterContext(patch("airv4.track.VAR", root))
        for survey in self.surveys:
            rounds.immutable(rounds.location(survey["uid"]), encode(survey))

    def test_original_classifier(self):
        self.assertEqual(tuple(az.YUSEONG), YUSEONG)
        expected = [
            ("20261031_0505", "20261101_0455", 287, 281, 5, 0, 70),
            ("20261103_1721", "20261104_1717", 282, 278, 2, 1, 58),
        ]
        for s, (a, b, n, valid, stalled, gaps, effective) in zip(self.surveys, expected, strict=True):
            with self.subTest(uid=s["uid"]):
                self.assertEqual((s["snaps"], s["registered"], s["effective"], s["undetermined"]),
                                 (n, 122, effective, 0))
                self.assertEqual((s["valid"], s["stalled"], s["gaps"]), (valid, stalled, gaps))
                original = az.load_snapshots(b, a)
                verdict, base_valid, base_stalled, base_gaps = az.classify(original)
                self.assertEqual((base_valid, base_stalled, base_gaps), (valid, stalled, gaps))
                self.assertEqual({d["id"] for d in s["devices"]}, set(verdict[verdict.dong.isin(YUSEONG)].index))
                changed, stamps, gap, hub_ok = az.intervals(original)
                self.assertEqual([parse(t).replace(tzinfo=None) for t in s["times"]], list(stamps))
                for d in s["devices"]:
                    rid = d["id"]
                    row = verdict.loc[rid]
                    self.assertEqual(d["flags"], [flag for flag in az.FLAGS if row[flag]])
                    self.assertEqual((d["rate"], d["silence"], d["last"], d["status"], d["dong"]),
                                     (row.rate, row.max_silence, row.last_date, row.status, row.dong))
                    codes = "".join("x" if skip else "r" if update else "-"
                                    for skip, update in zip(gap | ~hub_ok, changed[rid]))
                    self.assertEqual(d["codes"], codes)
                    self.assertEqual(d["updates"], codes.count("r"))
                    self.assertEqual(d["valid"], valid)

    def test_changes_and_evidence(self):
        a, b = self.surveys
        self.assertEqual(b["previous_revision"], a["revision"])
        self.assertEqual(Counter(c["change"] for c in b["changes"]), {"신규": 12, "지속": 52, "실효 유지": 58})
        self.assertFalse(any(c["resumed_at"] for c in b["changes"] if c["change"] == "신규"))
        self.assertIsNone(a["collection"])
        self.assertTrue(all(item["responded_at"] is None for item in a["inputs"]))
        self.assertEqual(rounds.load(a["uid"]), a)

    def test_replay_idempotent_and_isolated(self):
        start, end = parse("2026-11-04T17:22"), parse("2026-11-05")
        replay = rounds.archive(start, end)
        path = rounds.location(replay["uid"])
        stamp = path.stat().st_mtime_ns
        self.assertEqual(rounds.archive(start, end), replay)
        self.assertEqual(stamp, path.stat().st_mtime_ns)
        self.assertEqual(rounds.list_rounds("replay"), [replay["uid"]])
        self.assertEqual((replay["snaps"], replay["valid"], replay["stalled"]), (80, 77, 2))
        self.assertEqual(rounds.list_rounds("live"), [])
        self.assertEqual(rounds.load("history-1"), self.surveys[0])
        self.assertEqual(rounds.load("history-2"), self.surveys[1])
        with self.assertRaises(ValueError):
            rounds.immutable(path, b"different")
        with self.assertRaises(ValueError):
            rounds.archive(start, end, previous=self.surveys[1])
        self.assertEqual(rounds.load(replay["uid"]), replay)

    def test_field_events_are_separate(self):
        survey = rounds.archive(parse("2026-11-04T17:22"), parse("2026-11-04T17:38"))
        rid = survey["devices"][0]["id"]
        args = (survey["uid"], rid, parse(survey["end"]) + dt.timedelta(hours=1), "TEST-ONLY")
        confirm(*args)
        confirm(*args)
        row = next(r for r in track("replay", rid) if r["uid"] == survey["uid"])
        self.assertEqual(len(row["field"]), 1)
        self.assertEqual(rounds.load(survey["uid"]), survey)
        self.assertFalse(any(r["field"] for r in track("history", rid)))
        with self.assertRaises(ValueError):
            confirm(survey["uid"], "unknown", args[2], "TEST-ONLY")
