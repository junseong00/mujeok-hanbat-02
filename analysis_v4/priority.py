"""기존 우선 점검과 독립적인 추가 검토 사유. 순위에 임의 가중치를 합산하지 않는다."""

from statistics import mean

from .diagnosis import RULES

ASCENDING = ("eff", "eff_pct")
DESCENDING = ("new", "new_no_report", "persistent", "legacy_facilities", "facilities",
              "population_202201", "area_km2_est", "nearest_km", "observed_km")


def rank(rows):
    """동점 공동 순위. 자료 없음은 순위도 비워 둔다."""
    for key in ASCENDING + DESCENDING:
        def score(row):
            if key in ASCENDING and row["priority"] is None:
                return None
            return row[key]

        values = sorted((score(r) for r in rows if score(r) is not None), reverse=key in DESCENDING)
        for row in rows:
            value = score(row)
            row["ranks"][key] = values.index(value) + 1 if value is not None else None


def mean_distance(links):
    distances = [link["km"] for link in links if link]
    return round(mean(distances), 3) if distances else None


def reasons(row, low_pct, new_min):
    if row["priority"] is not False:
        return []
    result = []
    if row["eff"] * 100 < low_pct * row["reg"]:
        result.append(f"실효율 {row['eff_pct']:.1f}%가 {low_pct}% 미만")
    if row["new"] is not None and row["new"] >= new_min:
        result.append(f"신규 이상 의심 {row['new']}대 중 무보고 {row['new_no_report']}대")
    return result


def districts(devices, compared, context, facilities, links):
    rows = []
    for dong, data in context.items():
        members = [d for d in devices if d["dong"] == dong]
        places = [f for f in facilities if f["coordinate_dong"] == dong]
        reg = len(members)
        eff = sum(d["state"] == "실효" for d in members)
        old = sum(d["legacy_state"] == "실효" for d in members)
        held = sum(d["state"] == "보류" for d in members)
        new = [d for d in members if d["change"] == "신규"]
        school = sum(f["type"] == "초등학교" for f in places)
        row = dict(
            dong=dong, reg=reg, eff=eff, held=held, legacy_eff=old,
            eff_pct=100 * eff / reg if reg and not held else None,
            priority=eff <= RULES["priority_max"] if reg and not held else None,
            legacy_priority=(old <= RULES["priority_max"]
                             if reg and all(d["legacy_state"] != "보류" for d in members) else None),
            nr=sum("무보고" in d["flags"] for d in members),
            rep=sum(d["updates"] > 0 for d in members),
            zero=sum("0 고착" in d["flags"] for d in members),
            new=len(new) if compared else None,
            new_no_report=sum("무보고" in d["flags"] for d in new) if compared else None,
            became_no_report=sum(d["became_no_report"] is True for d in members) if compared else None,
            persistent=sum(d["change"] == "지속" for d in members) if compared else None,
            longest_suspect_rounds=max((d["suspect_rounds"] for d in members), default=None),
            legacy_facilities=sum(f["legacy_dong"] == dong for f in facilities),
            facilities=len(places), school=school, welfare=len(places) - school,
            facility_ids=[f["id"] for f in places],
            nearest_km=mean_distance(f["nearest"] for f in places),
            observed_km=mean_distance(links[f["id"]] for f in places),
            ranks={}, **data,
        )
        row["reasons"] = reasons(row, RULES["low_pct"], RULES["new_min"])
        row["additional"] = bool(row["reasons"])
        rows.append(row)
    rank(rows)
    return rows


def threshold_sweep(rows):
    return [dict(low_pct=pct, new_min=n,
                 additional=sorted(r["dong"] for r in rows if reasons(r, pct, n)))
            for pct in (15, 20, 25, 30) for n in (3, 5)]
