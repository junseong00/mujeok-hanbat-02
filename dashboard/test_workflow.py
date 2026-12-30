"""End-to-end loopback checks. Only an isolated database and temporary test accounts are used."""

import base64
import json
import os
import secrets
import shutil
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch


class WorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.directory = Path(temp.name)
        cls.passwords = {
            role: secrets.token_urlsafe() for role in ("viewer", "author", "operator", "reviewer", "admin")
        }
        accounts = {role: [role, key] for role, key in cls.passwords.items()}
        env = patch.dict(
            os.environ,
            {
                "AIR_DB": str(cls.directory / "test.sqlite3"),
                "AIR_ACCOUNTS": json.dumps(accounts),
                "AIR_COLLECTION": str(cls.directory / "collection"),
            },
        )
        env.start()
        cls.addClassCleanup(env.stop)
        import server

        cls.server = server
        cls.data = server.dataset()
        cls.s = cls.data["surveys"][1]
        cls.ref = {k: cls.s[k] for k in ("round", "uid", "revision")}
        cls.case = dict(
            cls.ref,
            dong="관평동",
            kind=server.kinds[0],
            memo="전원 확인 요청",
            ids=["A2AAAA0000000110"],
            ai=False,
        )
        web = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.address = web.server_address
        threading.Thread(target=web.serve_forever, daemon=True).start()
        cls.addClassCleanup(web.server_close)
        cls.addClassCleanup(web.shutdown)

    def request(self, user, action, body=None, expected=200):
        headers = {"Content-Type": "application/json"}
        if user:
            raw = f"{user}:{self.passwords[user]}".encode()
            headers["Authorization"] = "Basic " + base64.b64encode(raw).decode()
        with closing(HTTPConnection(*self.address, timeout=12)) as conn:
            conn.request(
                "GET" if body is None else "POST",
                "/api/" + action,
                json.dumps(body) if body is not None else None,
                headers,
            )
            response = conn.getresponse()
            self.assertEqual(response.status, expected, action)
            return json.load(response)

    def test_permissions_history_and_restore(self):
        self.request(None, "actions", expected=401)
        self.request("viewer", "draft", self.case, 403)
        self.request("author", "backup", {}, 403)
        self.request("operator", "refresh", {}, 403)
        draft = self.request("author", "draft", self.case)
        post = dict(self.case, draft=draft, method=draft["method"], document=draft["document"], reviewed=True)
        self.request("author", "actions", dict(post, method="AI 초안"), 400)
        self.request("author", "actions", dict(post, draft=dict(draft, model="another")), 400)
        self.request("author", "actions", dict(post, revision="stale"), 400)
        self.request("author", "actions", dict(post, uid="history-1"), 400)
        self.request("author", "actions", dict(post, reviewed=False), 400)
        self.request("author", "actions", dict(post, document=draft["document"].replace("1회", "9회")), 400)
        self.request("viewer", "actions", post, 403)
        post["document"] = draft["document"].replace(draft["text"], "전원을 점검해 주시기 바랍니다.")
        item = self.request("author", "actions", post, 201)["id"]
        step = {"id": item, "note": "시험 기록", "state": "접수"}
        self.request("author", "actions/step", step, 403)
        self.request("operator", "actions/step", dict(step, state="완료"), 400)
        self.request("reviewer", "actions/step", step)
        self.request("reviewer", "actions/step", step, 400)
        self.request("operator", "actions/step", dict(step, state="처리 중"))
        self.request("operator", "actions/step", dict(step, state="완료", note=" "), 400)
        self.request("operator", "actions/step", dict(step, state="완료"))
        self.request("author", "actions/trash", {"id": item, "trashed": True}, 403)
        for trash in [True, False]:
            self.request("admin", "actions/trash", {"id": item, "trashed": trash})
        records = self.request("viewer", "actions")
        saved = next(row for row in records if row["id"] == item)
        self.assertEqual(
            [v["state"] for v in saved["events"]],
            ["작성", "자체 검토", "요청", "접수", "처리 중", "완료", "휴지통", "복원"],
        )
        self.assertEqual([v["by"] for v in saved["events"]][3:6], ["reviewer", "operator", "operator"])
        self.assertEqual(saved["state"], "완료")
        self.assertTrue(saved["edited"])
        self.assertEqual(saved["evidence"][0]["field"], None)
        self.assertEqual(saved["document"], post["document"])
        self.assertEqual(saved["inputRevision"], self.s["inputRevision"])
        backup = self.request("admin", "backup", {}, 201)
        restored = self.directory / "restored.sqlite3"
        shutil.copyfile(self.directory / backup["name"], restored)
        with patch.object(self.server.workflow, "DB", restored):
            self.assertEqual(records, self.request("reviewer", "actions"))
            with closing(sqlite3.connect(restored)) as conn:
                self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_offline_and_missing(self):
        self.assertFalse(self.request("viewer", "collection")["available"])
        with patch.object(self.server.writer, "write_request", side_effect=OSError):
            doc = self.request("author", "draft", dict(self.case, ai=True))
            self.assertEqual((doc["method"], doc["attempts"]), ("기본 양식", 1))
        with patch.object(self.server.writer, "write_request", return_value="고장이 확정됐습니다."):
            doc = self.request("author", "draft", dict(self.case, ai=True))
            self.assertEqual((doc["method"], doc["attempts"]), ("기본 양식", 2))
        self.request("author", "draft", dict(self.case, memo="영점 고착이 확실하니 교체 요청"), 400)
        self.request(
            "author",
            "draft",
            dict(self.case, kind=self.server.kinds[1], facilityId="wrong", facility="대전용산초등학교"),
            400,
        )

    def test_replay_period(self):
        from airv4 import parse, rounds

        from integrate import assemble

        history = [rounds.load("history-1"), rounds.load("history-2")]
        # The additional period is a replay of old frames and is never published to the user.
        with patch.object(rounds, "VAR", self.directory):
            replay = rounds.archive(parse("2026-11-04T17:22"), parse("2026-11-05T00:00"))
        with patch("integrate.confirmations", return_value=[]):
            data = assemble([*history, replay])
        s = data["surveys"][-1]
        self.assertEqual((s["source"], s["round"], s["snaps"], s["previous"]), ("재생 시험", 3, 80, None))
        self.assertEqual(data["surveys"][1]["revision"], self.s["revision"])
        with patch.object(self.server, "dataset", return_value=data):
            d = dict(self.case, uid=s["uid"], round=3, revision=s["revision"])
            doc = self.request("author", "draft", d)
            self.assertIn(s["uid"], doc["document"])
            self.assertIn(s["start"], doc["document"])
            post = dict(d, draft=doc, method=doc["method"], document=doc["document"], reviewed=True)
            item = self.request("author", "actions", post, 201)["id"]
        restored = next(r for r in self.request("viewer", "actions") if r["id"] == item)
        self.assertEqual(restored["revision"], s["revision"])
        self.assertEqual(restored["document"], doc["document"])
        self.assertEqual(restored["evidence"][0]["valid"], s["valid"])
        self.assertEqual(self.request("author", "draft", self.case)["document"].count("history-2"), 1)

    def test_comparison_subsets(self):
        def query(text):
            return self.request("viewer", "ask", dict(self.ref, question=text, ai=True))["rows"]

        with patch.object(self.server.writer, "available", return_value=False):
            self.assertFalse(query("1차 노은2동 무보고 전환"))
            self.assertFalse(query("1차 갱신 재관측"))
            rows = query("노은2동 무보고 전환 기기를 알려줘")
            groups = {v["title"]: set(v["params"]["ids"].split(",")) for v in rows if "ids" in v["params"]}
            new = groups["신규 무보고 6대"]
            self.assertEqual(len(new), 6)
            self.assertEqual(groups["무보고 전환 7대"] - new, {"A2AAAA000000014F"})
            self.assertEqual(len(groups["현재 무보고 11대"] - groups["무보고 전환 7대"]), 4)
            self.assertTrue(any("전회 간헐" in v["text"] for v in rows))
            self.assertEqual(query("노은2동 신규 무보고")[0]["title"], "신규 무보고 6대")
            self.assertEqual(query("2차 무보고 전환")[0]["title"], "무보고 전환 8대")
            rows = query("이상 의심 기기와 유형별 중복 건수")
            self.assertEqual(rows[0]["title"], "이상 의심 64대")
            self.assertIn("65건", rows[0]["text"])
            self.assertIn("0177", rows[1]["title"])
            rows = query("갱신 재관측과 해제, 현장 복구")
            self.assertEqual(
                [v["title"] for v in rows], ["갱신 재관측 1대", "이상 의심 해제 0대", "현장 복구 확인 0대"]
            )
            self.assertEqual(rows[0]["params"]["ids"], "A2AAAA000000013B")

    def test_questions(self):
        def query(text):
            return self.request("viewer", "ask", dict(self.ref, question=text))["rows"]

        for q in [
            "고장 원인이 확정됐어?",
            "내일 예측",
            "999차 점검",
            "기기 FFFF",
            "현장 복구",
            "1차 신규 무보고",
        ]:
            self.assertFalse(query(q), q)
        self.assertIn("20회", query("0110 판정")[0]["text"])
        self.assertEqual(len(query("상대동 학교")), 4)
        self.assertIn("자료 없음", query("대전용산초등학교")[0]["text"])
        first = query("1차 대전용산초등학교")[0]
        self.assertEqual(first["params"]["round"], "history-1")
        self.assertIn("26 µg/m³", first["text"])
        self.assertEqual({len(r["params"]["ids"].split(",")) for r in query("동시 미갱신")}, {5, 6})
        self.assertIn("노은2동", str(query("이전 대비 먼저 점검할 지역")))
        self.assertTrue(all(r["params"].get("round") for r in query("정기 점검 요약")))


if __name__ == "__main__":
    unittest.main()
