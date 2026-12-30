"""Join immutable session 1 frames to session 2 decisions. Do not infer missing readings."""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from airv4 import BASE, encode, parse
from airv4.rounds import history, list_rounds, load
from airv4.track import confirmations
from analysis_v4 import analyze


def time_label(value):
    t = parse(value)
    return t.strftime("%Y-%m-%d %H:%M:%S" if t.second else "%Y-%m-%d %H:%M")


def facility(f):
    closest = f["nearest"]
    return {
        "id": f["id"],
        "name": " ".join(f["name"].split()),
        "type": f["type"],
        "lat": f["lat"],
        "lon": f["lon"],
        "dong": f["coordinate_dong"] or "미배정",
        "originalDong": f["legacy_dong"],
        "match": f["match"],
        "address": f["address"],
        "asOf": f["as_of"],
        "issues": f["issues"],
        "status": f["status_in_source"] or "자료 없음",
        "allocation": "행정동 확인 전" if f["confirmed_dong"] is None else "확인 " + f["confirmed_dong"],
        "station": closest["name"] if closest else "자료 없음",
        "km": closest and closest["km"],
    }


def normalize(s, a, rules, number):
    assert s["uid"] == a["round_id"] and s["revision"] == a["revision"]
    original = {d["id"]: d for d in s["devices"]}
    resumed = {c["id"]: time_label(c["resumed_at"]) for c in s["changes"] if c["resumed_at"]}
    field = {e["id"]: time_label(e["checked_at"]) + " · " + e["evidence"] for e in confirmations(s["uid"])}
    devices = []
    for d in a["devices"]:
        rid = d["id"]
        frame = original[rid]
        valid = frame["codes"].count("-") + frame["codes"].count("r")
        assert d["updates"] == frame["codes"].count("r") and d["valid"] == valid
        assert len(frame["obs"]) == len(s["times"]) == len(frame["codes"]) + 1
        hold = " · ".join(f"{key} 보류({value})" for key, value in d["holds"].items())
        devices.append(
            dict(
                d,
                obs=frame["obs"],
                codes=frame["codes"],
                hold=hold,
                pending=d["state"] == "보류",
                silence=round(d["silence"], 2) if d["silence"] is not None else None,
                rateLabel=f"{100 * d['updates'] / valid:.1f}%" if valid else "—",
                resumed=resumed.get(rid),
                resumedWithin=list(map(time_label, frame["resumed_at"])),
                field=field.get(rid),
            )
        )
    districts = []
    for r in a["districts"]:
        local = [d for d in devices if d["dong"] == r["dong"]]
        assert r["reg"] == len(local) and r["eff"] == sum(d["state"] == "실효" for d in local)
        districts.append(dict(r, extra=" · ".join(r["reasons"]), pending=r["held"]))
    districts.sort(key=lambda d: (d["priority"] is None, d["eff"], d["dong"]))
    air = a["air"]
    hourly = {
        k: [[time_label(t), int(v) if float(v).is_integer() else v] for t, v in rows]
        for k, rows in air["hourly"].items()
    }
    return {
        "uid": s["uid"],
        "round": number,
        "previous": s["previous_uid"] if a["compared"] else None,
        "rule": a["rule_version"],
        "revision": a["analysis_revision"],
        "inputRevision": s["revision"],
        "source": {"history": "기존 점검", "live": "연속 수집", "replay": "재생 시험"}[s["source"]],
        "period": s["period"],
        "partial": s["partial"],
        "minSamples": rules["zero_min"],
        "summary": a["summary"],
        "start": time_label(s["start"]),
        "end": time_label(s["end"]),
        "times": list(map(time_label, s["times"])),
        "inputs": [{k: v[k] for k in ("ref", "sha256")} for v in s["inputs"]],
        "snaps": s["snaps"],
        "intervals": s["intervals"],
        "valid": s["valid"],
        "stalled": s["stalled"],
        "gaps": s["gaps"],
        "unknown": s["unknown"],
        "collection": s["collection"],
        "groups": a["groups"],
        "excluded": a["excluded"],
        "resumed": list(resumed),
        "devices": devices,
        "districts": districts,
        "hourly": hourly,
        "observed": air["nearest_observed"],
    }


def assemble(raw):
    report = analyze(raw, boundary=os.getenv("AIR_BOUNDARY"), verify_inputs=True)
    surveys, empty = [], []
    for s, a in zip(raw, report["rounds"], strict=True):
        if not s["snaps"] or not s["devices"]:
            empty.append(s["uid"])
            continue
        surveys.append(normalize(s, a, report["rules"], len(surveys) + 1))
    return {
        "surveys": surveys,
        "empty": empty,
        "facilities": [facility(f) for f in report["facilities"]],
        "stations": report["stations"],
        "commit": BASE,
        "rules": report["rules"],
    }


def prepare(target=HERE / "public/data.json"):
    ids = list_rounds("history")
    raw = (
        [load("history-1"), load("history-2")] if {"history-1", "history-2"} <= set(ids) else list(history())
    )
    raw.extend(load(uid) for uid in list_rounds("live"))
    data = assemble(raw)
    target.with_suffix(".tmp").write_bytes(encode(data))
    target.with_suffix(".tmp").replace(target)
    for s in data["surveys"]:
        print(s["uid"], s["rule"], s["summary"]["after"])
    if data["empty"]:
        print("자료 없음", data["empty"])


if __name__ == "__main__":
    prepare()
