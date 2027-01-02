"""Loopback-only dashboard and inspection history. Serves only the Vite output."""

import datetime as dt
import gzip
import hmac
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import sys
from contextlib import closing
from functools import lru_cache
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import urlparse

import workflow
import writer

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
PORT = int(os.getenv("AIR_PORT", "8176"))
sys.path.insert(0, str(ROOT.parent))
from airv4 import VAR, ledger, now
from airv4.rounds import list_rounds

KST = workflow.KST
kinds = ["원인 확인·복구 요청", "대체 정보 안내", "CCTV 기둥 점검", "기타 조치"]
DRAFT_KEY = secrets.token_bytes()
refreshing = Lock()


def collection():
    path = Path(os.environ.get("AIR_COLLECTION", VAR / "live"))
    if not (path / "collection.sqlite3").is_file():
        return {"available": False}
    with closing(ledger.connect(path)) as db:
        report = ledger.report(db, now())
        latest = report.pop("latest")
        loaded = {s["uid"] for s in dataset()["surveys"]} | set(dataset()["empty"])
        return dict(
            report,
            available=True,
            status=latest["status"] if latest else None,
            unpublished=len(set(list_rounds("live")) - loaded),
        )


@lru_cache(maxsize=1)
def read_dataset(stamp):
    return json.loads((DIST / "data.json").read_text())


def dataset():
    return read_dataset((DIST / "data.json").stat().st_mtime_ns)


def survey(d):
    # Round numbers are display labels. Never resolve a stale tab to a different inspection.
    s = next((v for v in dataset()["surveys"] if v["uid"] == d["uid"]), None)
    if not s or type(d["round"]) is not int or s["round"] != d["round"] or s["revision"] != d["revision"]:
        raise ValueError()
    return s


def check_case(d):
    if d["kind"] not in kinds:
        raise ValueError()
    s = survey(d)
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
    if d.get("facility") and 1 != sum(
        f["id"] == d["facilityId"] and f["name"] == d["facility"] and f["dong"] == d["dong"]
        for f in dataset()["facilities"]
    ):
        raise ValueError()
    if not d.get("facility") and d.get("facilityId"):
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
    link = survey["observed"][target["id"]]
    return link if link and survey["hourly"].get(link["name"]) else None


def notice_parts(d, devices):
    """Resolve facts from the selected survey for generation, live checks and saving."""
    if any(v.get("pending") for v in devices):
        raise ValueError()
    if not devices and not d.get("facility"):
        raise ValueError()
    s = survey(d)
    dong, kind = d["dong"], d["kind"]
    area = next(a for a in s["districts"] if a["dong"] == dong)
    recipient = RECIPIENTS[kinds.index(kind)]
    facts = [
        f"{s['start']} ~ {s['end']} 점검 결과, 유성구 {dong}의 등록 측정기 {area['reg']}대 중 실효 기기는 {area['eff']}대입니다."
    ]
    facts.append(f"점검 회차 {s['uid']} · 적용 규칙 {s['rule']}")
    count = sum(bool(v["flags"]) for v in devices)
    if count:
        facts.append(f"점검 대상 {len(devices)}대 중 {count}대에서 이상 징후가 확인되었습니다.")
    elif devices:
        facts.append("선택한 기기는 실효 판정 기준을 충족했습니다.")
    else:
        facts.append("시설 안내를 위한 점검 결과입니다.")
    for v in devices:
        labels = " · ".join("간헐 보고" if x == "간헐" else x for x in v["flags"]) or "실효"
        line = f"· {v['id']}　{labels}　보고율 {v['rateLabel']}"
        if "0 고착" in v["flags"]:
            line += f"　PM10 양수 관측 {v['positive']}회 중 PM2.5가 0인 관측 {v['zero']}회"
        elif v["flags"]:
            line += f"　최장 무갱신 {v['silence']:g}분"
        if v.get("hold"):
            line += f"　{v['hold']}"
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
        f = next(f for f in dataset()["facilities"] if f["id"] == d["facilityId"])
        if f["km"] is None:
            raise ValueError()
        recipient = f["name"] + " 담당자"
        facts.append(
            f"안내 대상은 {f['name']}이며 가장 가까운 국가측정소는 {f['station']}입니다. 직선거리는 {f['km']:.2f} km입니다."
        )
        if f.get("allocation"):
            facts.append(
                f"시설 {f['id']} · 좌표 기준 {dong} · 기존 배정 {f['originalDong']} · {f['allocation']} · 현재 운영 미확인"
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
        a["dong"] in body and a["dong"] != d["dong"] for a in survey(d)["districts"]
    ):
        request_error = "요청 문단에서 다른 행정동 이름을 제외하세요."
    if not request_error and re.search(r"[가-힣]+(?:초등학교|복지관|요양원)", body):
        request_error = "시설명은 수신처와 안내 근거에만 표시하세요."

    if not request_error and disputed_zero(d) and re.search(r"고착", body):
        request_error = "표본 부족으로 보류한 고착을 요청 문단에서 단정하지 마세요."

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


def disputed_zero(d):
    return any(v.get("hold") and "0 고착" not in v["flags"] for v in check_case(d))


def review_warning(memo, text):
    if memo and "회신" not in memo and "회신" in text:
        return "메모에 없던 회신 요청이 포함되어 있습니다. 필요 여부를 검토하세요."
    return ""


def draft(d, devices):
    parts = notice_parts(d, devices)
    failures = []

    def compose(text, method, attempts, message=""):
        doc = "\n".join(
            [parts["recipient"], parts["title"], "", *parts["facts"], "", text, "", parts["footer"]]
        )
        return {
            "text": text,
            "failures": failures,
            "document": doc,
            "checks": verify(d, parts, doc),
            "method": method,
            "attempts": attempts,
            "message": " ".join(filter(None, [warning, message, review_warning(d["memo"], text)])),
            "model": writer.model_name() if attempts else "",
        }

    memo = d["memo"].strip()
    warning = ""
    if disputed_zero(d) and re.search(r"(영점|0)\s*고착", memo):
        # Keep the original memo in the record, and flag the conflict in all three arms.
        warning = "메모의 고착 판정은 표본 부족으로 보류되어 확인 요청으로 바꿨습니다."
        memo = re.sub(
            r"무보고(?:와|\s*·)\s*(?:영점|0)\s*고착이\s*(?:동시에\s*)?(?:나타난|발생한)\s*원인",
            "무보고 원인과 영점 측정 기록",
            memo,
        )
        if re.search(r"(영점|0)\s*고착", memo):
            # A mixed or otherwise ambiguous statement needs an explicit human correction.
            raise ValueError("보류 항목 확인 필요")
    attempts = 0
    message = ""
    if d.get("ai", True):
        feedback = ""
        for attempts in (1, 2):
            try:
                text = writer.write_request(d["kind"], parts["guidance"], memo, feedback)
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
                failures.append("모델 호출 실패")
                message = "AI를 사용할 수 없어 기본 양식을 불러왔습니다."
                break
            result = compose(
                text, "AI 초안", attempts, "요청 문단을 한 번 다시 작성했습니다." if attempts > 1 else ""
            )
            feedback = writer.request_problem(text, d, generated=True) or result["checks"][-1]["reason"]
            if not feedback and all(c["ok"] for c in result["checks"]):
                return result
            failures.append(feedback or "문서 대조 실패")
        if not message:
            message = "AI 요청 문단이 두 번의 검증을 통과하지 못해 기본 양식을 불러왔습니다."
    text = REQUESTS[kinds.index(d["kind"])]
    if memo:
        text += "\n담당자 요청 사항　" + memo
    return compose(text, "기본 양식", attempts, message)


def receipt(d, draft, actor):
    # The client may edit the request, never the source/method or the original draft.
    payload = [
        actor["name"],
        d["uid"],
        d["revision"],
        d["dong"],
        d["ids"],
        d["kind"],
        d.get("facility", ""),
        d["memo"],
        d.get("facilityId"),
        draft["method"],
        draft["model"],
        draft["attempts"],
        draft["document"],
        draft["message"],
    ]
    return hmac.digest(DRAFT_KEY, json.dumps(payload).encode(), "sha256").hex()


def save(d, devices, actor):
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
    s = survey(d)
    data.update(
        sourceCommit=dataset()["commit"],
        uid=s["uid"],
        revision=s["revision"],
        inputRevision=s["inputRevision"],
        rule=s["rule"],
        start=s["start"],
        end=s["end"],
        author=actor["name"],
        valid=s["valid"],
        evidence=[{k: v for k, v in device.items() if k not in {"obs", "codes"}} for device in devices],
    )
    if data["facility"]:
        f = next(f for f in dataset()["facilities"] if f["id"] == d["facilityId"])
        station = observed_station(f, s)
        data["facilityEvidence"] = dict(
            f,
            available=station["name"] if station else "",
            kmObserved=station["km"] if station else None,
            last=s["hourly"][station["name"]][-1] if station else None,
        )
    if doc:
        original = d["draft"]
        if original["method"] != d["method"] or not secrets.compare_digest(
            receipt(d, original, actor), original["receipt"]
        ):
            raise ValueError()
        data.update(
            model=original["model"],
            attempts=original["attempts"],
            edited=original["document"] != doc,
            original=original["document"],
            warning=original["message"],
        )
    return workflow.save(data, actor)


@lru_cache(maxsize=10)
def compressed(path, stamp):
    return gzip.compress(path.read_bytes(), compresslevel=5)


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, data, mime="application/json; charset=utf-8", zipped=False):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        if code == 401:
            self.send_header("WWW-Authenticate", 'Basic realm="Yuseong Air", charset="UTF-8"')
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store" if self.path.startswith("/api/") else "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https://server.arcgisonline.com; frame-ancestors 'self'; object-src 'none'; base-uri 'none'",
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
        actor = workflow.identity(self.headers.get("Authorization", ""))
        if not actor:
            return self.reply(401, {})
        if name == "/api/session":
            return self.reply(200, actor)
        try:
            if name == "/api/actions":
                return self.reply(200, workflow.records(urlparse(self.path).query == "include=trash"))
            if name == "/api/collection":
                return self.reply(200, collection())
        except (ValueError, OSError, sqlite3.Error):
            return self.reply(503, {})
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
            if not isinstance(d, dict):
                raise TypeError()
            actor = workflow.identity(self.headers.get("Authorization", ""))
            if not actor:
                return self.reply(401, {})
            if self.path == "/api/refresh":
                workflow.authorize(actor, "refresh")
                if not refreshing.acquire(blocking=False):
                    return self.reply(409, {})
                try:
                    from integrate import prepare

                    prepare(DIST / "data.json")
                    return self.reply(200, {"updated": True})
                finally:
                    refreshing.release()
            if self.path == "/api/backup":
                return self.reply(201, workflow.backup(actor))
            if self.path in ("/api/actions/trash", "/api/actions/step"):
                return self.reply(200, workflow.update(d, actor, trash=self.path.endswith("/trash")))
            if self.path == "/api/ask":
                from answers import answer

                return self.reply(200, answer(d, survey(d), dataset()))
            workflow.authorize(actor, self.path.removeprefix("/api/"))
            devices = check_case(d)
            if self.path == "/api/actions":
                return self.reply(201, save(d, devices, actor))
            if self.path == "/api/draft":
                result = draft(d, devices)
                result["receipt"] = receipt(d, result, actor)
                return self.reply(200, result)
            if self.path == "/api/verify":
                return self.reply(200, verify(d, notice_parts(d, devices), d["document"]))
            self.reply(404, {})
        except PermissionError:
            self.reply(403, {})
        except (ValueError, KeyError, TypeError) as error:
            if str(error) == "보류 항목 확인 필요":
                return self.reply(
                    400, {"message": "표본 부족으로 보류된 고착 판정을 메모에서 빼고 다시 작성하세요."}
                )
            self.reply(400, {})
        except (sqlite3.Error, OSError, AssertionError):
            self.reply(503, {})


if __name__ == "__main__":
    if not (DIST / "data.json").exists():
        raise SystemExit("Run npm run data and npm run build first")
    http = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Yuseong Air http://127.0.0.1:{PORT} · {dt.datetime.now(KST).isoformat()}", flush=True)
    http.serve_forever()
