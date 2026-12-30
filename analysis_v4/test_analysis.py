"""회차·대장·경계는 읽기 전용으로 대조한다. 시험 결과를 운영 회차에 저장하지 않는다."""

import json
import unittest
from collections import Counter
from datetime import timedelta
from unittest.mock import patch

from shapely.geometry import box

from airv4 import SAMPLES, digest, encode, parse, rounds
from airv4.diagnose import device
from . import _validate, analyze, diagnosis, spatial


class History(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch("airv4.rounds.immutable"):
            cls.surveys = list(rounds.history())
            stop = parse("2026-11-05")
            short = rounds.archive(parse("2026-11-04 23:20"), stop)
            single = rounds.archive(parse("2026-11-04 23:56"), stop)
            empty = rounds.build("replay-empty", "custom", stop, stop + timedelta(days=1), [], previous=short)
        cls.result = analyze([*cls.surveys, short, empty, single], verify_inputs=True)
        cls.first, cls.second, cls.short, cls.empty, cls.single = cls.result["rounds"]
        cls.fac = cls.result["facilities"]

    def test_replay_without_evidence(self):
        self.assertEqual(self.short["snaps"], 8)
        self.assertEqual(self.short["summary"]["after"]["undetermined"], 75)
        self.assertEqual(self.single["summary"]["after"]["undetermined"], 122)
        self.assertEqual(self.empty["registered"], 0)
        for r in (self.short, self.empty, self.single):
            self.assertFalse(r["compared"])
            self.assertEqual((r["excluded"], r["groups"], r["air"]["hourly"]), ([], [], {}))
            self.assertTrue(all(d["priority"] is None for d in r["districts"] if d["held"] or not d["reg"]))

    def test_baseline_and_totals(self):
        for r, raw, expected in zip((self.first, self.second), self.surveys, (
            (287, 281, 5, 0, 70, 52, 33, 2, 53), (282, 278, 2, 1, 58, 64, 41, 7, 66)
        ), strict=True):
            snaps, valid, stalls, gaps, eff, suspect, nr, intermittent, total = expected
            self.assertEqual((r["snaps"], r["valid"], r["stalled"], r["gaps"]), (snaps, valid, stalls, gaps))
            self.assertEqual(Counter(x["reason"] for x in r["skipped_intervals"]),
                             Counter(stalled=stalls, gap=gaps))
            self.assertEqual(r["revision"], digest(encode({k: v for k, v in raw.items() if k != "revision"})))
            self.assertEqual(r["analysis_revision"], digest(encode({k: v for k, v in r.items()
                                                                   if k != "analysis_revision"})))
            for tag, zeros, hits, held in (("before", 17, total, 0), ("after", 16, total - 1, nr)):
                counts = r["summary"][tag]
                self.assertEqual(counts["by_type"], {"무보고": nr, "저보고": 1, "간헐": intermittent,
                                                     "0 고착": zeros, "이상값": 0})
                self.assertEqual((counts["effective"], counts["suspect"], counts["total_flags"],
                                  counts["zero_held"]), (eff, suspect, hits, held))
            self.assertEqual(len({d["id"] for d in r["devices"] if d["flags"]}), suspect)
            self.assertEqual(sum(len(d["flags"]) for d in r["devices"]), total - 1)
            self.assertEqual(sum(d["eff"] for d in r["districts"]), eff)
            changed = [d for d in r["devices"] if d["flags"] != d["legacy_flags"]]
            self.assertEqual([d["id"] for d in changed], ["A2AAAA0000000110"])
            d = changed[0]
            self.assertEqual((d["updates"], d["positive"], d["zero"]), (0, 1, 1))
            self.assertEqual(d["legacy_flags"], ["무보고", "0 고착"])
            self.assertEqual(d["flags"], ["무보고"])
            self.assertIn("표본 부족", d["holds"]["0 고착"])

    def test_sensitivity(self):
        for r, expected in [(self.first, [65, 68, 70, 71, 72, 72]), (self.second, [56, 58, 58, 59, 59, 64])]:
            sweep = r["sensitivity"]
            self.assertEqual([sweep["silence_min"][str(t)]["effective"] for t in (15, 20, 30, 60, 120, 180)],
                             expected)
            for t in (15, 20, 30, 60, 120):
                self.assertEqual(sweep["silence_min"][str(t)]["priority"],
                                 sorted(d["dong"] for d in r["districts"] if d["priority"]))
            for n in (2, 5, 10, 20, 30, 50):
                self.assertEqual(sweep["zero_min"][str(n)]["by_type"]["0 고착"], 16)
        self.assertEqual(self.second["sensitivity"]["zero_min"]["200"]["by_type"]["0 고착"], 15)

    def test_groups_and_independent_follow_up(self):
        self.assertEqual(self.first["groups"], [])
        near, cross = self.second["groups"]
        self.assertEqual([s[-4:] for s in near["ids"]], ["0100", "0118", "0152", "015D", "015F", "0167"])
        self.assertTrue(near["predates_round"])
        self.assertEqual(near["dongs"], ["노은2동"])
        self.assertEqual([s[-4:] for s in cross["ids"]], ["0012", "0016", "0034", "00F4", "026E"])
        self.assertEqual((len(cross["dongs"]), cross["span_sec"], cross["common_silence_min"]), (3, 29, 170))
        for event in (near, cross):
            self.assertIsNone(event["onset"])
            self.assertEqual(event["cause"], "원인 미확인")
        # 2차 이후 단면은 이 검산에서만 사용한다.
        new = {d["id"]: d["last"] for d in self.second["devices"] if d["change"] == "신규"}
        self.assertEqual(len(new), 12)
        post = sorted(p for p in SAMPLES.glob("*.json") if "20261104_1722" <= p.stem <= "20261104_2357")
        self.assertEqual(len(post), 80)
        for path in post:
            rows = json.loads(path.read_bytes())["resultList"]
            self.assertEqual(new, {x["resource_id"]: x["date"] for x in rows if x["resource_id"] in new})

    def test_districts_and_ranks(self):
        districts = {d["dong"]: d for d in self.second["districts"]}
        self.assertEqual(len(districts), 13)
        self.assertEqual({d for d, x in districts.items() if x["priority"]}, {"구즉동", "관평동", "상대동"})
        self.assertEqual({d for d, x in districts.items() if x["additional"]}, {"원신흥동", "온천1동", "노은2동"})
        n = districts["노은2동"]
        self.assertEqual((n["reg"], n["eff"], n["new_no_report"], n["became_no_report"]), (13, 2, 6, 7))
        self.assertEqual([n["ranks"][k] for k in ("eff", "eff_pct", "new")], [4, 3, 1])
        self.assertEqual(districts["상대동"]["ranks"]["eff"], districts["관평동"]["ranks"]["eff"])
        self.assertTrue(all("노은2동" in x["additional"] for x in self.second["sensitivity"]["additional"]))
        self.assertTrue(all(d["new"] is None for d in self.first["districts"]))
        self.assertTrue(all(d["observed_km"] is None for d in districts.values()))
        self.assertEqual(sum(d["facilities"] for d in districts.values()), 130)

    def test_registry(self):
        self.assertEqual(len({f["id"] for f in self.fac}), 130)
        self.assertEqual(self.result["facility_summary"], dict(rows=130, unique_points=112,
                         mismatches={"초등학교": 7, "복지시설": 4}, unassigned=0))
        self.assertFalse(any(f["legacy_dong"] == "상대동" for f in self.fac))
        schools = [f for f in self.fac if f["coordinate_dong"] == "상대동"]
        self.assertEqual({f["name"] for f in schools},
                         {"대전복용초등학교", "대전상대초등학교", "대전상원초등학교", "대전원신흥초등학교복용분교장"})
        self.assertTrue(all(f["status_in_source"] == "운영" and f["as_of"] == "2026-09-20" for f in schools))
        self.assertTrue(all(f["confirmed_dong"] is None and f["current_operation"] is None for f in self.fac))
        self.assertEqual(sum(f["status_in_source"] is None for f in self.fac), 88)
        self.assertEqual(sum(f["address_check"]["points"] > 0 for f in self.fac), 49)
        self.assertEqual({f["id"] for f in self.fac if "같은 좌표의 주소 상이" in f["issues"]},
                         {"15154811/3", "15154811/24"})
        self.assertEqual(sum("같은 명칭·좌표의 복수 행" in f["issues"] for f in self.fac), 2)

    def test_station_dates(self):
        first, second = self.first["air"], self.second["air"]
        self.assertEqual(first["label_counts"], {"상대동(대전)": 23, "관평동": 23})
        for rows in first["hourly"].values():
            self.assertEqual(len(rows), 22)
            self.assertIn("2026-11-01T00:00:00+09:00", dict(rows))
            self.assertTrue(all(parse(self.first["start"]) + timedelta(hours=1) <= parse(t)
                                <= parse(self.first["end"]) for t, _ in rows))
        self.assertEqual(sum(first["nearest_observed"][f["id"]] == f["nearest"] for f in self.fac), 55)
        self.assertEqual(second["hourly"], {})
        self.assertEqual(second["status"], "자료 없음")
        self.assertEqual(second["nearest_observed"], {f["id"]: None for f in self.fac})

    def test_integrity(self):
        a, b = self.surveys
        with self.assertRaises(ValueError):
            _validate(dict(b, registered=999), {}, False)
        with self.assertRaises(ValueError):
            _validate(b, {a["uid"]: dict(self.first, revision="wrong")}, False)
        self.assertIsNone(_validate(b, {}, False))


class EdgeCases(unittest.TestCase):
    def test_minimum_sample_and_fraction(self):
        template = dict(flags=[], valid=25, rate=1, silence=0)
        for n, zero, state in [(0, 0, "보류"), (19, 19, "보류"), (20, 19, "이상 의심"), (20, 18, "실효")]:
            out = diagnosis.verdict(dict(template, positive=n, zero=zero), 20, 30)
            self.assertEqual(out["state"], state)
            self.assertEqual(bool(out["holds"]), n < 20)
        out = diagnosis.verdict(dict(template, positive=0, zero=0, flags=["이상값"]), 20, 30)
        self.assertEqual(out["flags"], ["이상값"])
        self.assertEqual(out["state"], "이상 의심")

    def test_no_valid_intervals_and_duplicate_observations(self):
        start = parse("2026-11-04 00:00")
        times = [start + timedelta(minutes=i * 5) for i in range(25)]
        obs = [["2026-11-04 00:00:00", 0, 1, 1]] * 25
        for kind in ("gap", "unknown", "stalled", "valid"):
            d = device("A", "관평동", obs, times, [kind] * 24)
            row, = diagnosis.assess([d], None)
            self.assertEqual((row["positive"], row["zero"]), (1, 1))
            if kind == "valid":
                self.assertEqual(row["flags"], ["무보고"])
            else:
                self.assertEqual((row["state"], row["flags"]), ("보류", []))
                self.assertIsNone(row["rate"])

    def test_groups_require_valid_intervals_and_bounded_span(self):
        start = parse("2026-11-04 00:00")
        times = [(start + timedelta(minutes=5 * i)).isoformat() for i in range(8)]
        rows = [dict(id=str(i), dong="관평동", last=(start + timedelta(seconds=sec)).isoformat(),
                     change="신규", flags=["저보고"]) for i, sec in enumerate((0, 30, 60, 115))]
        survey = dict(times=times, intervals=["valid"] * 7,
                      devices=[dict(id=d["id"], codes="r------") for d in rows])
        event, = diagnosis.groups(survey, rows)
        self.assertEqual((event["ids"], event["span_sec"]), (["0", "1", "2"], 60))
        for reason in ("stalled", "gap", "unknown"):
            survey["intervals"][3] = reason
            self.assertEqual(diagnosis.groups(survey, rows), [])
        survey["intervals"][3] = "valid"
        survey["devices"][1]["codes"] = "r----x-"
        self.assertEqual(diagnosis.groups(survey, rows), [])

    def test_registration_and_hold(self):
        self.assertEqual(diagnosis.change("이상 의심", None, True), "신규 등록")
        self.assertEqual(diagnosis.change("이상 의심", {"state": "보류"}, True), "비교 보류")
        self.assertEqual(diagnosis.change("보류", {"state": "이상 의심"}, True), "비교 보류")
        self.assertEqual(diagnosis.change("실효", {"state": "이상 의심"}, True), "해제")

    def test_ambiguous_or_invalid_point(self):
        areas = {"A": box(0, 0, 1, 1), "B": box(1, 0, 2, 1)}
        for lon in (0, 1, 3, None, 181):
            self.assertIsNone(spatial.locate(0.5, lon, areas)[0])
        areas["C"] = box(0.1, 0.1, 0.9, 0.9)
        self.assertIsNone(spatial.locate(0.5, 0.5, areas)[0])

    def test_missing_hourly_is_not_zero(self):
        a = parse("2026-10-31 23:00")
        b = parse("2026-11-01 00:00")
        stations = [dict(name="A", lat=36, lon=127)]
        facilities = [dict(id="1", nearest=stations[0], lat=36, lon=127)]
        result = spatial.station_links(facilities, stations, {"A": {a: 99, b: 0}}, a, b)
        self.assertEqual(result["hourly"], {"A": [[b.isoformat(), 0]]})
        result = spatial.station_links(facilities, stations, {"A": {a: 99}}, a, b)
        self.assertIsNone(result["nearest_observed"]["1"])
        self.assertEqual(result["hourly"], {})
