"""v3 판정의 스트리밍 구현. 원래 classify 함수와 기기별로 대조하는 회귀 시험은 test_history.py에 있다."""

import datetime as dt
from collections import defaultdict

from . import parse

RULE = "v3-3e1967f-pairs-v1"
YUSEONG = ("온천1동", "온천2동", "노은1동", "노은2동", "노은3동", "신성동", "전민동",
           "구즉동", "관평동", "원신흥동", "상대동", "진잠동", "학하동")


def interval(before, current, seconds):
    if seconds > 900:
        return "gap"
    if seconds <= 0:
        return "unknown"
    # 대전 전체의 공통 ID로 허브 변화를 확인한다. 등록 변동 자체는 갱신이 아니다.
    if any(before[rid] != current[rid] for rid in before.keys() & current.keys()):
        return "valid"
    return "stalled" if before.keys() == current.keys() else "unknown"


def device(rid, dong, obs, times, intervals):
    codes = []
    seen = set()
    positive = zero = silence = run = 0
    bad = False
    resumed = []
    for i, row in enumerate(obs):
        if row and row[0] not in seen:
            date, fine, coarse, _ = row
            seen.add(date)
            positive += int(coarse > 0)
            zero += int(coarse > 0 and fine == 0)
            if coarse > 500 or fine > 500 or parse(date) > times[i] + dt.timedelta(seconds=60):
                bad = True
        if i == 0:
            continue
        kind, prior = intervals[i - 1], obs[i - 1]
        if not row or not prior or kind in ("gap", "unknown"):
            codes.append("x")
            run = 0
        elif kind == "stalled":
            codes.append("x")
        elif row[0] != prior[0]:
            codes.append("r")
            if run >= 1800 and row[0] > prior[0]:
                resumed.append(times[i].isoformat())
            run = 0
        else:
            codes.append("-")
            run += (times[i] - times[i - 1]).total_seconds()
            silence = max(run, silence)

    updates = codes.count("r")
    valid = updates + codes.count("-")
    rate = updates / valid if valid else None
    flags = []
    if valid:
        if rate == 0:
            flags.append("무보고")
        elif rate < 0.5:
            flags.append("저보고")
        elif silence >= 1800:
            flags.append("간헐")
        if positive and zero / positive >= 0.95:
            flags.append("0 고착")
        if bad:
            flags.append("이상값")
    return dict(id=rid, dong=dong, last=obs[-1][0], status=obs[-1][3], valid=valid, updates=updates,
                rate=rate, silence=silence / 60, positive=positive, zero=zero, flags=flags,
                codes="".join(codes), obs=obs, resumed_at=resumed, trailing_silence=run / 60,
                verdict=("이상 의심" if flags else "실효") if valid else "보류")


def analyze(frames):
    times, intervals = [], []
    series = defaultdict(dict)
    before = {}
    members = {}
    for i, (stamp, rows) in enumerate(frames):
        current = {r["resource_id"]: r["date"] for r in rows}
        if i:
            intervals.append(interval(before, current, (stamp - times[-1]).total_seconds()))
        before = current
        times.append(stamp)
        members = {}
        for r in rows:
            if r["neighborhood"] in YUSEONG:
                rid = r["resource_id"]
                members[rid] = r["neighborhood"]
                series[rid][i] = [r["date"], r["valuePm25"], r["valuePm10"], r["deviceStatus"]]
    # 등록은 마지막 전체 명부 기준. 중간에 없었던 단면은 null을 유지한다.
    devices = [device(rid, members[rid], [series[rid].get(i) for i in range(len(times))], times, intervals)
               for rid in sorted(members)]
    return dict(start=times[0].isoformat() if times else None, end=times[-1].isoformat() if times else None,
                snaps=len(times), times=[t.isoformat() for t in times], intervals=intervals,
                valid=intervals.count("valid"), gaps=intervals.count("gap"),
                stalled=intervals.count("stalled"), unknown=intervals.count("unknown"),
                devices=devices, registered=len(devices),
                effective=sum(d["verdict"] == "실효" for d in devices),
                suspect=sum(d["verdict"] == "이상 의심" for d in devices),
                undetermined=sum(d["verdict"] == "보류" for d in devices))


def changes(previous, current):
    if not previous or not previous["snaps"] or not current["snaps"]:
        return []
    before = {d["id"]: d for d in previous["devices"]}
    after = {d["id"]: d for d in current["devices"]}
    result = []
    for rid in sorted(before.keys() | after.keys()):
        old, new = before.get(rid), after.get(rid)
        resumed_at = None
        if old is None:
            change = "신규 등록"
        elif new is None:
            change = "등록 제외"
        else:
            if "보류" in (old["verdict"], new["verdict"]):
                change = "비교 보류"
            elif new["flags"]:
                change = "지속" if old["flags"] else "신규"
            else:
                change = "해제" if old["flags"] else "실효 유지"
            # 갱신 재관측은 현장 복구나 정확한 복구 시점의 증거가 아니다.
            if "무보고" in old["flags"] or old["trailing_silence"] >= 30:
                resumed_at = next((t for t, row in zip(current["times"], new["obs"])
                                   if row and row[0] > old["last"]), None)
        result.append(dict(id=rid, change=change, before=old and old["flags"], after=new and new["flags"],
                           resumed_at=resumed_at))
    return result
