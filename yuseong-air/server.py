"""Loopback-only dashboard and inspection history. Serves only the Vite output."""

import datetime as dt
import gzip
import json
import os
import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import mimetypes
import writer

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
PORT = int(os.getenv("AIR_PORT", "8173"))
DB = Path(os.getenv("AIR_DB", ROOT / "var" / "history.sqlite3"))
KST = dt.timezone(dt.timedelta(hours=9))
os.umask(0o077)
DB.parent.mkdir(exist_ok=True, parents=True)
kinds = ["원인 확인·복구 요청", "대체 정보 안내", "CCTV 기둥 점검", "기타 조치"]
with closing(sqlite3.connect(DB)) as db:
    db.execute(
        "CREATE TABLE IF NOT EXISTS actions(id INTEGER PRIMARY KEY, created TEXT NOT NULL, data TEXT NOT NULL)"
    )
    db.commit()


@lru_cache(maxsize=1)
def dataset():
    return json.loads((DIST / "data.json").read_text())


def check_case(d):
    if type(d["round"]) is not int or d["round"] not in (1, 2) or d["kind"] not in kinds:
        raise ValueError()
    s = dataset()["surveys"][d["round"] - 1]
    ids = d["ids"]
    pool = [v for v in s["devices"] if v["dong"] == d["dong"]]
    if (
        not pool
        or not isinstance(ids, list)
        or len(set(ids)) != len(ids)
        or not set(ids) <= {v["id"] for v in pool}
    ):
        raise ValueError()
    if not isinstance(d["memo"], str) or len(d["memo"]) > 1000:
        raise ValueError()
    if d.get("facility") and not any(
        f["name"] == d["facility"] and f["dong"] == d["dong"] for f in dataset()["facilities"]
    ):
        raise ValueError()
    return [v for v in pool if v["id"] in ids]


def save(d, devices):
    doc = d["document"]
    if not isinstance(doc, str) or len(doc) > 16000 or not (doc.strip() or d["memo"].strip()):
        raise ValueError()
    if d["method"] not in ("AI 초안", "기본 양식", "직접 기록"):
        raise ValueError()
    if doc and (
        not all(k in doc for k in ("수신", "제목", "붙임", d["dong"], *d["ids"])) or not d.get("reviewed")
    ):
        raise ValueError()
    if doc:
        s = dataset()["surveys"][d["round"] - 1]
        district = next(x for x in s["districts"] if x["dong"] == d["dong"])
        expected = f"유성구 {d['dong']}의 등록 측정기 {district['reg']}대 중 실효 기기는 {district['eff']}대입니다."
        if (
            expected not in doc
            or s["start"] + " ~ " + s["end"] not in doc
            or sorted(re.findall("A2AAAA[A-Z0-9]{10}", doc)) != sorted(d["ids"])
        ):
            raise ValueError()
        for v in devices:
            labels = " · ".join("간헐 보고" if x == "간헐" else x for x in v["flags"]) or "실효"
            line = f"· {v['id']}　{labels}　보고율 {100 * v['updates'] / s['valid']:.1f}%"
            if line not in doc:
                raise ValueError()
    data = {k: d[k] for k in ["round", "dong", "ids", "kind", "memo", "document", "method"]}
    data["facility"] = d.get("facility", "")
    created = dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")
    with closing(sqlite3.connect(DB)) as db:
        row = db.execute(
            "INSERT INTO actions(created,data) VALUES (?,?)",
            (created, json.dumps(data, ensure_ascii=False)),
        )
        db.commit()
        return {"id": row.lastrowid}


@lru_cache(maxsize=10)
def compressed(path, stamp):
    return gzip.compress(path.read_bytes(), compresslevel=5)


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, data, mime="application/json; charset=utf-8", zipped=False):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store" if self.path.startswith("/api/") else "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'self'; object-src 'none'; base-uri 'none'",
        )
        if zipped:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def allowed(self):
        return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self.allowed():
            return self.reply(403, {})
        name = urlparse(self.path).path
        if name == "/api/actions":
            with closing(sqlite3.connect(DB)) as db:
                rows = db.execute("SELECT id,created,data FROM actions ORDER BY id DESC")
                return self.reply(200, [dict(id=i, created=t, **json.loads(s)) for i, t, s in rows])
        if name == "/api/model":
            path = writer.model_path()
            return self.reply(200, {"available": bool(path and path.is_file())})
        path = (DIST / (name.lstrip("/") or "index.html")).resolve()
        if not path.is_relative_to(DIST) or not path.is_file():
            return self.reply(404, {})
        zipped = "gzip" in self.headers.get("Accept-Encoding", "") and path.suffix in (
            ".html",
            ".css",
            ".js",
            ".json",
            ".svg",
        )
        content = compressed(path, path.stat().st_mtime_ns) if zipped else path.read_bytes()
        self.reply(200, content, mimetypes.guess_type(path)[0] or "application/octet-stream", zipped)

    do_HEAD = do_GET

    def do_POST(self):
        origin = urlparse(self.headers.get("Origin", "")).hostname
        if (
            not self.allowed()
            or origin not in ("localhost", "127.0.0.1", None)
            or self.headers.get_content_type() != "application/json"
        ):
            return self.reply(403, {})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size < 100000:
                return self.reply(413, {})
            d = json.loads(self.rfile.read(size))
            devices = check_case(d)
            if self.path == "/api/actions":
                return self.reply(201, save(d, devices))
            if self.path == "/api/draft":
                flags = sorted(set(f for v in devices for f in v["flags"]))
                summary = f"선택한 측정기 {len(devices)}대, 이상 의심 유형 {', '.join(flags) or '없음'}"
                try:
                    text = writer.write_request(d["dong"], d["kind"], summary, d["memo"])
                except Exception as exc:
                    print("Local writer unavailable", type(exc).__name__, flush=True)
                    return self.reply(503, {})
                return self.reply(200, {"text": text})
            self.reply(404, {})
        except (ValueError, KeyError, TypeError):
            self.reply(400, {})
        except sqlite3.Error:
            self.reply(503, {})


if __name__ == "__main__":
    if not (DIST / "data.json").exists():
        raise SystemExit("Run npm run data and npm run build first")
    http = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Yuseong Air http://127.0.0.1:{PORT} · {dt.datetime.now(KST).isoformat()}", flush=True)
    http.serve_forever()
