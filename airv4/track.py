"""측정시각 갱신 재관측과 사람이 근거를 남긴 현장 복구 확인을 분리한다."""

import json
import re

from . import VAR, digest, encode, now, parse
from .rounds import immutable, list_rounds, load


def confirmations(uid):
    survey = load(uid)
    for path in sorted((VAR / survey["source"] / "field" / uid).glob("*.json")):
        raw = path.read_bytes()
        entry = json.loads(raw)
        if entry["revision"] != survey["revision"] or digest(raw) != path.stem or entry["uid"] != uid:
            raise ValueError("현장 근거 또는 참조 회차 검증 실패")
        yield entry


def confirm(uid, rid, checked_at, evidence):
    survey = load(uid)
    if not any(d["id"] == rid for d in survey["devices"]):
        raise ValueError("해당 회차의 기기 ID가 아닙니다")
    if checked_at < parse(survey["start"]) or checked_at > now():
        raise ValueError("현장 확인 시각 확인 필요")
    if not re.fullmatch(r"[가-힣a-zA-Z0-9._-]{1,80}", evidence):
        raise ValueError("개인정보 없이 점검 기록 번호를 입력하세요")
    event = dict(type="현장 복구 확인", uid=uid, revision=survey["revision"], id=rid,
                 checked_at=checked_at.isoformat(), evidence=evidence, source=survey["source"])
    raw = encode(event)
    immutable(VAR / survey["source"] / "field" / uid / (digest(raw) + ".json"), raw)
    return event


def track(source, rid, period=None):
    for uid in list_rounds(source):
        s = load(uid)
        if period and period != s["period"]:
            continue
        device = next((d for d in s["devices"] if d["id"] == rid), None)
        change = next((c for c in s["changes"] if c["id"] == rid), None)
        if device or change:
            yield dict(uid=uid, revision=s["revision"], period=s["period"], previous_uid=s["previous_uid"],
                       start=s["start"], end=s["end"], verdict=device and device["verdict"],
                       flags=device and device["flags"], last=device and device["last"], comparison=change,
                       resumed_within=device and device["resumed_at"],
                       field=[e for e in confirmations(uid) if e["id"] == rid])
