"""Loopback-only dashboard and inspection history. Serves only the Vite output."""

import datetime as dt
import gzip
import json
import math
import mimetypes
import os
import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import writer

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
PORT = int(os.getenv("AIR_PORT", "8174"))
DB = Path(os.getenv("AIR_DB", ROOT / "var" / "history.sqlite3"))
KST = dt.timezone(dt.timedelta(hours=9))
os.umask(0o077)
DB.parent.mkdir(exist_ok=True, parents=True)
kinds = ["원인 확인·복구 요청", "대체 정보 안내", "CCTV 기둥 점검", "기타 조치"]
with closing(sqlite3.connect(DB)) as db:
    db.execute(
        "CREATE TABLE IF NOT EXISTS actions(id INTEGER PRIMARY KEY, created TEXT NOT NULL, data TEXT NOT NULL)"
    )
    db.execute("CREATE TABLE IF NOT EXISTS trash(action_id INTEGER PRIMARY KEY REFERENCES actions(id))")
    db.commit()


def set_trashed(data):
    if type(data) is not dict or type(data.get("id")) is not int or type(data.get("trashed")) is not bool:
        raise ValueError()
    item = data["id"]
    if not 0 < item < 2**63:
        raise ValueError()
    with closing(sqlite3.connect(DB)) as db:
        if not db.execute("SELECT 1 FROM actions WHERE id = ?", (item,)).fetchone():
            raise ValueError()
        if data["trashed"]:
            db.execute("INSERT OR IGNORE INTO trash(action_id) VALUES (?)", (item,))
        else:
            db.execute("DELETE FROM trash WHERE action_id = ?", (item,))
        db.commit()
    return {"id": item, "trashed": data["trashed"]}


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
        or not isinstance(d["dong"], str)
        or not isinstance(ids, list)
        or len(set(ids)) != len(ids)
        or not set(ids) <= {v["id"] for v in pool}
    ):
        raise ValueError()
    if not isinstance(d["memo"], str) or len(d["memo"]) > 1000:
        raise ValueError()
    if not isinstance(d.get("facility", ""), str) or (d.get("facility") and d["kind"] != kinds[1]):
        raise ValueError()
    if d.get("facility") and not any(
        f["name"] == d["facility"] and f["dong"] == d["dong"] for f in dataset()["facilities"]
    ):
        raise ValueError()
    return [v for v in pool if v["id"] in ids]


RECIPIENTS = [
    "대전광역시 미세먼지 측정망 담당 부서",
    "관내 초등학교 및 복지시설 담당자",
    "유성구 방범 CCTV 담당 부서",
    "유성구 환경 담당 부서",
]
REQUESTS = [
    "해당 측정기의 전원과 통신 상태를 확인하고, 이상이 확인되면 복구 계획과 조치 결과를 회신해 주시기 바랍니다.",
    "안내 전 국가측정소의 최신 관측시각과 공표값을 확인해 주시기 바랍니다. 해당 관측값은 시설 자체의 측정값과 다를 수 있습니다.",
    "방범 CCTV 기둥 현장 점검 시 측정기 전원과 통신 표시등을 확인하고 결과를 공유해 주시기 바랍니다.",
    "관련 자료를 검토하신 후 조치 내용을 회신해 주시기 바랍니다.",
]


def observed_station(target, survey):
    # Same great-circle ordering as nearestAvailable in src/domain.ts.
    def distance(station):
        lat, lon = math.radians(target["lat"]), math.radians(target["lon"])
        y, x = math.radians(station["lat"]), math.radians(station["lon"])
        return math.sin((lat - y) / 2) ** 2 + math.cos(lat) * math.cos(y) * math.sin((lon - x) / 2) ** 2

    eligible = (p for p in dataset()["stations"] if survey["hourly"].get(p["name"]))
    return min(eligible, key=distance, default=None)


def notice_parts(d, devices):
    """Resolve facts from the selected survey for generation, live checks and saving."""
    if not devices and not d.get("facility"):
        raise ValueError()
    s = dataset()["surveys"][d["round"] - 1]
    dong, kind = d["dong"], d["kind"]
    area = next(a for a in s["districts"] if a["dong"] == dong)
    recipient = RECIPIENTS[kinds.index(kind)]
    facts = [
        f"{s['start']} ~ {s['end']} 점검 결과, 유성구 {dong}의 등록 측정기 {area['reg']}대 중 실효 기기는 {area['eff']}대입니다."
    ]
    count = sum(bool(v["flags"]) for v in devices)
    if count:
        facts.append(f"점검 대상 {len(devices)}대 중 {count}대에서 이상 징후가 확인되었습니다.")
    elif devices:
        facts.append("선택한 기기는 실효 판정 기준을 충족했습니다.")
    else:
        facts.append("시설 안내를 위한 점검 결과입니다.")
    for v in devices:
        labels = " · ".join("간헐 보고" if x == "간헐" else x for x in v["flags"]) or "실효"
        line = f"· {v['id']}　{labels}　보고율 {100 * v['updates'] / s['valid']:.1f}%"
        if "0 고착" in v["flags"]:
            line += f"　PM10 양수 관측 {v['positive']}회 중 PM2.5가 0인 관측 {v['zero']}회"
        elif v["flags"]:
            line += f"　최장 무갱신 {v['silence']}분"
        facts.append(line)
    guidance = [
        "측정망 담당자가 기기 상태를 점검하고 필요한 조치 결과를 회신하는 업무입니다.",
        "수신자는 시설 담당자입니다. 국가측정소 자료의 활용이나 최신 자료 재확인을 요청하세요.",
        "방범 담당자가 현장에서 기둥의 전원이나 측정기 연결 상태를 점검하는 업무입니다.",
        "담당 부서에 메모에서 요청한 업무 협조만 구합니다. 메모가 비어 있으면 조치 결과 회신을 요청합니다.",
    ][kinds.index(kind)]
    if kind == kinds[0]:
        flags = sorted({"영점 고착" if flag == "0 고착" else flag for v in devices for flag in v["flags"]})
        if flags:
            guidance += " 확인할 신호: " + ", ".join(flags) + ". 원인은 아직 확인되지 않았습니다."
    if d.get("facility"):
        f = next(f for f in dataset()["facilities"] if f["name"] == d["facility"] and f["dong"] == dong)
        recipient = f["name"] + " 담당자"
        facts.append(
            f"안내 대상은 {f['name']}이며 가장 가까운 국가측정소는 {f['station']}입니다. 직선거리는 {f['km']:.2f} km입니다."
        )
        station = observed_station(f, s)
        if station:
            name = station["name"]
            time, pm = s["hourly"][name][-1]
            facts.append(
                f"관측 자료가 있는 {name} 측정소에서 {time}에 관측한 PM2.5 농도는 {pm} µg/m³입니다. (한국환경공단 에어코리아)"
            )
        else:
            facts.append("해당 점검 기간의 국가측정소 관측값은 확보되지 않았습니다.")
            guidance += " 기간 내 관측 자료가 없어 최신 공표값 확인만 요청하세요."
    return {
        "recipient": "수신　" + recipient,
        "title": f"제목　유성구 {dong} 미세먼지 측정망 {kind}",
        "facts": facts,
        "footer": f"붙임　{dong} 측정기 점검표.  끝." if devices else "붙임　없음.  끝.",
        "guidance": guidance,
    }


def verify(d, parts, doc):
    if not isinstance(doc, str) or len(doc) > 16000:
        raise ValueError()
    lines = [x.strip() for x in doc.splitlines() if x.strip()]
    end = 2 + len(parts["facts"])
    body = "\n".join(lines[end:-1])
    request_error = writer.request_problem(body, d)
    if not request_error and any(
        a["dong"] in body and a["dong"] != d["dong"]
        for a in dataset()["surveys"][d["round"] - 1]["districts"]
    ):
        request_error = "요청 문단에서 다른 행정동 이름을 제외하세요."
    if not request_error and re.search(r"[가-힣]+(?:초등학교|복지관|요양원)", body):
        request_error = "시설명은 수신처와 안내 근거에만 표시하세요."

    def check(label, ok, message):
        return {"label": label, "ok": bool(ok), "reason": "" if ok else message}

    return [
        check(
            "수신처",
            lines[:1] == [parts["recipient"]],
            f"수신처를 확인하세요. 지정된 수신처는 ‘{parts['recipient'][3:]}’입니다.",
        ),
        check(
            "점검 대상·제목·붙임",
            lines[1:2] == [parts["title"]] and lines[-1:] == [parts["footer"]],
            "선택한 행정동, 조치 유형과 붙임을 원래대로 복원하세요.",
        ),
        check(
            "기기 ID·판정·인용 수치",
            lines[2:end] == parts["facts"],
            "점검 기간, 기기별 근거와 시설 관측값을 원래대로 복원하세요.",
        ),
        check("요청 문단", not request_error, request_error),
    ]


def draft(d, devices):
    parts = notice_parts(d, devices)

    def compose(text, method, attempts, message=""):
        doc = "\n".join(
            [parts["recipient"], parts["title"], "", *parts["facts"], "", text, "", parts["footer"]]
        )
        return {
            "text": text,
            "document": doc,
            "checks": verify(d, parts, doc),
            "method": method,
            "attempts": attempts,
            "message": message,
            "model": writer.model_name() if attempts else "",
        }

    attempts = 0
    message = ""
    if d.get("ai", True):
        feedback = ""
        for attempts in (1, 2):
            try:
                text = writer.write_request(d["kind"], parts["guidance"], d["memo"], feedback)
            except (
                OSError,
                HTTPException,
                ImportError,
                RuntimeError,
                ValueError,
                LookupError,
                TypeError,
            ) as exc:
                print("Local writer unavailable", type(exc).__name__, flush=True)
                message = "AI를 사용할 수 없어 기본 양식을 불러왔습니다."
                break
            result = compose(
                text, "AI 초안", attempts, "요청 문단을 한 번 다시 작성했습니다." if attempts > 1 else ""
            )
            feedback = writer.request_problem(text, d, generated=True) or result["checks"][-1]["reason"]
            if not feedback and all(c["ok"] for c in result["checks"]):
                return result
        if not message:
            message = "AI 요청 문단이 두 번의 검증을 통과하지 못해 기본 양식을 불러왔습니다."
    text = REQUESTS[kinds.index(d["kind"])]
    if d["memo"].strip():
        text += "\n담당자 요청 사항　" + d["memo"].strip()
    return compose(text, "기본 양식", attempts, message)


def save(d, devices):
    doc = d["document"]
    if not isinstance(doc, str) or not (doc.strip() or d["memo"].strip()):
        raise ValueError()
    if doc:
        if d.get("reviewed") is not True or d["method"] not in ("기본 양식", "AI 초안"):
            raise ValueError()
        if not all(c["ok"] for c in verify(d, notice_parts(d, devices), doc)):
            raise ValueError()
    elif d["method"] != "직접 기록":
        raise ValueError()
    data = {k: d[k] for k in ["round", "dong", "ids", "kind", "memo", "document", "method"]}
    data["facility"] = d.get("facility", "")
    if doc:
        data["sourceCommit"] = dataset()["commit"]
        if d["method"] == "AI 초안":
            data["model"] = writer.model_name()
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
                rows = db.execute(
                    "SELECT a.id,a.created,a.data,t.action_id FROM actions a "
                    "LEFT JOIN trash t ON t.action_id=a.id "
                    "WHERE t.action_id IS NULL OR ? ORDER BY a.id DESC",
                    (urlparse(self.path).query == "include=trash",),
                )
                return self.reply(200, [
                    dict(id=i, created=t, trashed=removed is not None, **json.loads(s))
                    for i, t, s, removed in rows
                ])
        if name == "/api/model":
            return self.reply(200, {"available": writer.available(), "name": writer.model_name()})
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
            if self.path == "/api/actions/trash":
                return self.reply(200, set_trashed(d))
            devices = check_case(d)
            if self.path == "/api/actions":
                return self.reply(201, save(d, devices))
            if self.path == "/api/draft":
                return self.reply(200, draft(d, devices))
            if self.path == "/api/verify":
                return self.reply(200, verify(d, notice_parts(d, devices), d["document"]))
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
