"""세션 1 판정에서 0 고착만 재판정하고 유형과 기기 단위 결과를 각각 집계한다."""

from collections import Counter, defaultdict

from airv4 import parse
from scripts.analyze_sensors import FLAGS

VERSION = "ys-review-1.0"
RULES = dict(zero_min=20, zero_pct=95, silence_min=30, group_min=3, span_sec=60,
             priority_max=1, low_pct=25, new_min=3)


def change(state, old, compared):
    if not compared:
        return "—"
    if old is None:
        return "신규 등록"
    if "보류" in (state, old["state"]):
        return "비교 보류"
    if state == "이상 의심":
        return "지속" if old["state"] == state else "신규"
    return "해제" if old["state"] == "이상 의심" else "—"


def verdict(d, zero_min, silence_min):
    flags = set(d["flags"]) - {"0 고착", "간헐"}
    holds = {}
    if not d["valid"]:
        flags -= {"무보고", "저보고"}
        holds["보고"] = "유효한 갱신 비교 구간 없음"
    elif d["rate"] >= 0.5 and d["silence"] >= silence_min:
        flags.add("간헐")
    if d["positive"] < zero_min:
        holds["0 고착"] = f"표본 부족 · PM10 양수 고유 관측 {d['positive']}회 / 최소 {zero_min}회"
    elif not d["valid"]:
        holds["0 고착"] = "유효한 갱신 비교 구간 없음"
    elif d["zero"] * 100 >= d["positive"] * RULES["zero_pct"]:
        flags.add("0 고착")
    # 한 항목이 보류돼도 다른 유형의 근거가 있으면 그 판정은 유지한다.
    state = "이상 의심" if flags else "보류" if holds else "실효"
    return dict(flags=[f for f in FLAGS if f in flags], holds=holds, state=state)


def assess(devices, previous):
    before = {d["id"]: d for d in previous["devices"]} if previous else {}
    result = []
    keys = ("id", "dong", "status", "last", "valid", "updates", "rate", "silence", "positive", "zero")
    for d in devices:
        old = before.get(d["id"])
        row = {k: d[k] for k in keys}
        row.update(verdict(d, RULES["zero_min"], RULES["silence_min"]))
        row["legacy_flags"] = list(d["flags"])
        row["legacy_state"] = d["verdict"]
        row["change"] = change(row["state"], old, previous is not None)
        row["became_no_report"] = (
            "무보고" in row["flags"] and "무보고" not in old["flags"]
            if old and row["valid"] and old["valid"] else None
        )
        row["suspect_rounds"] = (old["suspect_rounds"] + 1 if row["change"] == "지속"
                                 else int(row["state"] == "이상 의심"))
        result.append(row)
    return result


def counts(rows, legacy=False):
    prefix = "legacy_" if legacy else ""
    flags = Counter(f for d in rows for f in d[prefix + "flags"])
    states = Counter(d[prefix + "state"] for d in rows)
    return dict(by_type={f: flags[f] for f in FLAGS}, total_flags=sum(flags.values()),
                suspect=states["이상 의심"], effective=states["실효"], undetermined=states["보류"],
                multiple=sum(len(d[prefix + "flags"]) > 1 for d in rows),
                zero_held=0 if legacy else sum("0 고착" in d["holds"] for d in rows))


def sensitivity(devices):
    def scenario(z, minutes):
        rows = [verdict(d, z, minutes) for d in devices]
        eff = Counter(d["dong"] for d, r in zip(devices, rows) if r["state"] == "실효")
        uncertain = {d["dong"] for d, r in zip(devices, rows) if r["state"] == "보류"}
        dongs = {d["dong"] for d in devices}
        return dict(**counts(rows), priority=sorted(d for d in dongs - uncertain
                                                    if eff[d] <= RULES["priority_max"]))

    return dict(zero_min={str(z): scenario(z, RULES["silence_min"]) for z in (1, 2, 5, 10, 20, 30, 50, 200)},
                silence_min={str(t): scenario(RULES["zero_min"], t) for t in (15, 20, 30, 60, 120, 180)})


def terminal_run(codes, intervals, times):
    """회차 끝에서 역방향으로 유효 미갱신만 센다. 제외 구간을 가로질러 동시성을 주장하지 않는다."""
    i = len(intervals)
    while i and intervals[i - 1] == "valid" and codes[i - 1] == "-":
        i -= 1
    duration = (times[-1] - times[i]).total_seconds() / 60
    observed_update = i > 0 and intervals[i - 1] == "valid" and codes[i - 1] == "r"
    return duration, observed_update


def groups(survey, devices):
    """같은 동의 신규 무보고와 회차 내 마지막 측정시각 군집을 별도로 찾는다."""
    times = list(map(parse, survey["times"]))
    if not times:
        return []
    raw = {d["id"]: d for d in survey["devices"]}
    local, stopped = defaultdict(list), []
    duration = {}
    for d in devices:
        rid = d["id"]
        minutes, updated = terminal_run(raw[rid]["codes"], survey["intervals"], times)
        if minutes < RULES["silence_min"] or not d["last"]:
            continue
        last = parse(d["last"])
        duration[rid] = minutes
        if last > times[-1]:
            continue
        if d["change"] == "신규" and "무보고" in d["flags"]:
            local[d["dong"]].append(d)
        elif (updated and times[0] <= last
              and ("간헐" in d["flags"] or "저보고" in d["flags"])):
            stopped.append(d)

    def candidate(kind, title, members, text, concurrent):
        ids = sorted(d["id"] for d in members)
        last = {d["id"]: d["last"] for d in members}
        moments = [parse(v) for v in last.values()]
        spread = (max(moments) - min(moments)).total_seconds()
        common = round(min(duration[rid] for rid in ids), 3)
        if concurrent:
            text += f" 마지막 측정시각 차이 {spread:g}초."
        return dict(kind=kind, title=title, ids=ids, dongs=sorted({d["dong"] for d in members}),
                    last=last, span_sec=spread, common_silence_min=common, onset=None,
                    last_min=min(moments).isoformat(), last_max=max(moments).isoformat(),
                    predates_round=all(t < times[0] for t in moments),
                    detail=f"{text} 종료 직전 공통 유효 미갱신 {common:g}분. 원인 미확인.",
                    cause="원인 미확인", checks=["수집·중계 로그", "통신·전원 상태", "정비·운영 기록"])

    result = []
    for dong, rows in sorted(local.items()):
        if len(rows) >= RULES["group_min"]:
            result.append(candidate("local_new_no_report", f"{dong} 신규 무보고 {len(rows)}대", rows,
                                    "전회 실효에서 무보고로 전환. 동시 정지 여부 미확인.", False))
    # 각 시각을 시작점으로 한 최대 구간. 앞 구간에 포함된 부분집합과 연쇄적 범위 확장을 피한다.
    stopped.sort(key=lambda d: (parse(d["last"]), d["id"]))
    right = 0
    for left, start in enumerate(stopped):
        previous_right = right
        while right < len(stopped):
            delta = parse(stopped[right]["last"]) - parse(start["last"])
            if delta.total_seconds() > RULES["span_sec"]:
                break
            right += 1
        if right > previous_right and right - left >= RULES["group_min"]:
            rows = stopped[left:right]
            title = "여러 동" if len({d["dong"] for d in rows}) > 1 else rows[0]["dong"]
            result.append(candidate("last_time_cluster", f"{title} 동시 미갱신 후보 {len(rows)}대", rows,
                                    "회차 중 갱신 후 미갱신 지속.", True))
    return result
