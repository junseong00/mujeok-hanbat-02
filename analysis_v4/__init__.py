"""세션 1 회차를 읽고 세션 3에서 재사용할 판정·공간 근거를 생성한다."""

from collections import Counter

from airv4 import digest, encode, parse
from airv4.rounds import observations
from scripts.analyze_sensors import load_stations

from . import diagnosis, priority, spatial


def _validate(survey, seen, verify_inputs):
    uid = survey["uid"]
    if survey["schema"] != 1 or survey["rule_version"] != "v3-3e1967f-pairs-v1":
        raise ValueError(f"지원하지 않는 회차 형식 또는 판정 버전 {uid}")
    if uid in seen or digest(encode({k: v for k, v in survey.items() if k != "revision"})) != survey["revision"]:
        raise ValueError(f"중복 또는 변경된 회차 {uid}")
    if verify_inputs:
        if [t.isoformat() for t, _ in observations(survey)] != survey["times"]:
            raise ValueError(f"회차 원본 시각 불일치 {uid}")
    prev = seen.get(survey["previous_uid"])
    if prev and (prev["revision"] != survey["previous_revision"]
                 or (prev["source"], prev["period"]) != (survey["source"], survey["period"])
                 or parse(prev["window"]["end_exclusive"]) > parse(survey["window"]["start"])):
        raise ValueError(f"비교 기준 회차 불일치 {uid}")
    return prev


def _review(survey, prev, stations, readings, facilities, context, reference_hash):
    if not survey["snaps"] or (prev and not prev["snaps"]):
        prev = None
    compared = prev is not None
    devices = diagnosis.assess(survey["devices"], prev)
    before = diagnosis.counts(devices, legacy=True)
    after = diagnosis.counts(devices)
    for key in ("effective", "suspect", "undetermined"):
        if before[key] != survey[key]:
            raise ValueError(f"입력 회차 집계 불일치 {key}")
    if after["effective"] + after["suspect"] + after["undetermined"] != survey["registered"]:
        raise ValueError("기기별 판정 누락")
    left = parse(survey["start"] or survey["window"]["start"])
    right = parse(survey["end"]) if survey["end"] else left
    air = spatial.station_links(facilities, stations, readings, left, right)
    districts = priority.districts(devices, compared, context, facilities, air["nearest_observed"])
    excluded = (sorted({d["id"] for d in prev["devices"]} - {d["id"] for d in devices})
                if compared else [])
    skipped = [dict(start=survey["times"][i], end=survey["times"][i + 1], reason=kind)
               for i, kind in enumerate(survey["intervals"]) if kind != "valid"]
    result = {k: survey[k] for k in ("revision", "source", "period", "previous_uid",
                                      "partial", "start", "end", "snaps", "valid", "gaps", "stalled",
                                      "unknown", "registered")}
    result.update(
        round_id=survey["uid"], window=survey["window"].copy(),
        input_rule=survey["rule_version"], rule_version=diagnosis.VERSION,
        reference_hash=reference_hash, compared=compared,
        previous_analysis_revision=prev["analysis_revision"] if compared else None,
        summary=dict(before=before, after=after,
                     changes=dict(Counter(d["change"] for d in devices)) if compared else None),
        devices=devices, excluded=excluded, skipped_intervals=skipped,
        groups=diagnosis.groups(survey, devices), districts=districts, air=air,
        sensitivity=dict(**diagnosis.sensitivity(survey["devices"]),
                         additional=priority.threshold_sweep(districts)),
    )
    result["analysis_revision"] = digest(encode(result))
    return result


def analyze(rounds, *, boundary=None, verify_inputs=False):
    """입력 순서를 보존한다. 목록 안에서 previous_uid와 해시가 일치하는 앞 회차만 비교한다."""
    areas = spatial.boundaries(boundary)
    stations = [dict(name=name, lat=lat, lon=lon, gu=gu)
                for name, lat, lon, gu in load_stations()]
    facilities = spatial.facilities(areas, stations)
    context = spatial.context(areas)
    readings = spatial.observations()
    result = dict(
        rule_version=diagnosis.VERSION, rules=diagnosis.RULES.copy(),
        boundary=dict(date=spatial.BOUNDARY_VERSION, sha256=spatial.BOUNDARY_SHA256),
        stations=stations, facilities=facilities,
        facility_summary=dict(rows=len(facilities),
                              unique_points=len({(f["lat"], f["lon"]) for f in facilities}),
                              mismatches=dict(Counter(f["type"] for f in facilities if f["match"] == "불일치")),
                              unassigned=sum(f["coordinate_dong"] is None for f in facilities)),
    )
    reference_hash = digest(encode(result))
    seen = {}
    for survey in rounds:
        previous = _validate(survey, seen, verify_inputs)
        seen[survey["uid"]] = _review(survey, previous, stations, readings, facilities, context, reference_hash)
    return dict(**result, rounds=list(seen.values()))
