"""원본 다각형과 시설 대장 대조. 국가측정소는 회차 안에서 관측된 시간만 연결한다."""

import json
import math
import zipfile
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from shapely import transform
from shapely.geometry import Point, shape

from airv4 import ROOT, digest, parse
from scripts import analyze_sensors as az

BOUNDARY_SHA256 = "c01ef44a0eb00978662ba7a6240ccb1da287fb52abd85104a1758969d391132f"
BOUNDARY_VERSION = "2026-07-01"


def boundaries(path=None):
    paths = [Path(path)] if path else [
        ROOT / "dashboard/var/admin.geojson",
        ROOT.parent / "yuseong-air/var/admin.geojson",
    ]
    source = next((p for p in paths if p.is_file()), None)
    if source is None:
        raise FileNotFoundError("2026-07-01 원본 행정경계를 --boundary 경로로 지정하세요")
    raw = source.read_bytes()
    if digest(raw) != BOUNDARY_SHA256:
        raise ValueError("검증한 2026-07-01 원본 행정경계와 해시가 다릅니다")
    result = {
        f["properties"]["adm_nm"].split()[-1]: shape(f["geometry"])
        for f in json.loads(raw)["features"] if f["properties"]["sgg"] == "30200"
    }
    if set(result) != set(az.YUSEONG) or not all(p.is_valid for p in result.values()):
        raise ValueError("유성구 행정동 경계 누락 또는 잘못된 다각형")
    return result


def locate(lat, lon, areas):
    """경계 위, 중첩, 관외는 임의로 한 동에 배정하지 않는다."""
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None, "좌표 오류"
    point = Point(lon, lat)
    hits = [d for d, polygon in areas.items() if polygon.covers(point)]
    if not hits:
        return None, "경계 밖"
    if len(hits) != 1 or not areas[hits[0]].contains(point):
        return None, "경계선 또는 중첩"
    return hits[0], None


def context(areas):
    # 구면 원통 등적 투영. 면적은 공식 지적 통계와 구분한다.
    def project(x, y):
        return 6371.0088 * np.radians(x - 127), 6371.0088 * np.sin(np.radians(y))

    people = az.ac.read_csv(az.ac.one("15108901"))
    people = people[people["기준년월"] == "Jan-22"]
    totals = people["인구수"].astype(int).groupby(people["행정동이름"]).sum().to_dict()
    return {d: dict(population_202201=totals.get(d),
                    area_km2_est=round(transform(geometry, project, interleaved=False).area, 3))
            for d, geometry in areas.items()}


def source_records():
    schools = az.ac.read_csv(az.ac.one("15159184")).fillna("")
    for r in schools.to_dict("records"):
        addr = r["소재지도로명주소"]
        if ("대전광역시 유성구" in addr and r["학교급구분"] == "초등학교"
                and r["운영상태"] == "운영"):
            lot = r["소재지지번주소"]
            yield dict(id="15159184/" + r["학교ID"], type="초등학교", subtype=r["본교분교구분"],
                       name=r["학교명"], address=addr, lot_address=lot,
                       legal_dong=lot.split()[2] if len(lot.split()) >= 3 else None,
                       status_in_source=r["운영상태"], as_of=r["데이터기준일자"],
                       lat=float(r["위도"]), lon=float(r["경도"]), swapped=False)
    welfare = az.ac.read_csv(az.ac.one("15154811")).fillna("")
    for r in welfare.to_dict("records"):
        # 15154811 원본의 위도와 경도 열이 서로 바뀌어 있다.
        yield dict(id="15154811/" + r["관리번호"], type="복지시설", subtype=r["시설유형"],
                   name=r["시설명"], address=r["주소"], lot_address=None,
                   legal_dong=r["법정동명"] or None, status_in_source=None, as_of=r["기준년도"],
                   lat=float(r["경도"]), lon=float(r["위도"]), swapped=True)


def nearest(facility, stations):
    if not stations:
        return None
    km, name = min((az.ac.haversine(facility["lat"], facility["lon"], s["lat"], s["lon"]), s["name"])
                   for s in stations)
    return dict(name=name, km=round(km, 3))


def address_points():
    """15097270의 사업체 주소. 개인정보나 상호는 읽어오지 않는다."""
    points = defaultdict(set)
    cols = ["기준연도", "기준월", "도로명주소", "위도", "경도"]
    with zipfile.ZipFile(az.ac.one("15097270")) as archive:
        for member in archive.infolist():
            for encoding in ("utf-8-sig", "cp949"):
                try:
                    with archive.open(member) as file:
                        df = pd.read_csv(file, usecols=cols, encoding=encoding, dtype=str)
                    break
                except UnicodeDecodeError:
                    if encoding == "cp949":
                        raise
            december = df[(df["기준연도"] == "2022") & (df["기준월"] == "12")]
            for addr, lat, lon in december[cols[2:]].dropna().itertuples(index=False, name=None):
                points["".join(addr.split())].add((float(lat), float(lon)))
    return points


def facilities(areas, stations):
    # v3의 사업체 추정·원장 배정을 별도로 재계산한다. 이름이 같은 복수 행은 원자료 ID로 보존.
    old = defaultdict(list)
    for kind, name, lat, lon, dong in az.ac.load_points():
        if kind in az.ac.CANDIDATE_TYPES:
            old[kind, name, lat, lon].append(dong)
    records = list(source_records())
    points = address_points()
    if len({f["id"] for f in records}) != len(records):
        raise ValueError("시설 원본 ID 중복")
    addresses = defaultdict(set)
    names = Counter()
    for f in records:
        xy = f["lat"], f["lon"]
        addresses[xy].add("".join(f["address"].split()))
        names[xy, f["name"]] += 1
    for f in records:
        xy = f["lat"], f["lon"]
        key = f["type"], f["name"], *xy
        if len(set(old[key])) != 1:
            raise ValueError(f"기존 배정과 대조할 수 없는 원자료 {f['id']}")
        legacy = old[key].pop()
        dong, error = locate(*xy, areas)
        issues = []
        if error:
            issues.append(error)
        elif legacy != dong:
            issues.append("행정동 불일치")
        if not f["legal_dong"]:
            issues.append("법정동 누락")
        if not f["address"].startswith("대전광역시 유성구 ") or f["address"].count("유성구") != 1:
            issues.append("주소 표기 확인")
        if len(addresses[xy]) > 1:
            issues.append("같은 좌표의 주소 상이")
        if names[xy, f["name"]] > 1:
            issues.append("같은 명칭·좌표의 복수 행")
        matches = points.get("".join(f["address"].split()), set())
        distances = [az.ac.haversine(*xy, *p) * 1000 for p in matches]
        address_dongs = {locate(*p, areas)[0] for p in matches}
        if matches and address_dongs != {dong}:
            issues.append("동일 주소 사업체 좌표의 행정동 확인")
        f["address_check"] = dict(points=len(matches), dongs=sorted(d for d in address_dongs if d),
                                  min_m=round(min(distances), 1) if distances else None,
                                  max_m=round(max(distances), 1) if distances else None)
        f.update(legacy_dong=legacy, coordinate_dong=dong, confirmed_dong=None,
                 current_operation=None, issues=issues,
                 match="미배정" if not dong else "일치" if legacy == dong else "불일치",
                 nearest=nearest(f, stations) if error != "좌표 오류" else None)
    if any(old.values()):
        raise ValueError("기존 시설 일부가 대조에서 누락됐습니다")
    return records


def observations():
    """시간당 PM2.5. 중복 시각은 v3의 month 파일을 우선한다."""
    values = defaultdict(dict)
    for pattern in ("3month_*.json", "month_*.json"):
        for path in sorted((az.S / "airkorea").glob(pattern)):
            name = path.stem.split("_", 1)[1]
            for item in json.loads(path.read_bytes())["items"]:
                if item.get("pm25Flag"):
                    continue
                hour = item["dataTime"]
                if hour.endswith(" 24:00"):
                    t = parse(hour[:10]) + timedelta(days=1)
                else:
                    t = parse(hour)
                try:
                    value = float(item["pm25Value"])
                except (KeyError, ValueError, TypeError):
                    continue
                if value >= 0 and math.isfinite(value):
                    values[name][t] = value
    return values


def station_links(records, stations, readings, start, end):
    """마감 시각뿐 아니라 한 시간 구간 전체가 점검 기간에 포함되어야 사용한다."""
    hourly, label_counts = {}, {}
    for station in stations:
        name = station["name"]
        rows = sorted((t, v) for t, v in readings.get(name, {}).items() if start <= t <= end)
        if rows:
            label_counts[name] = len(rows)
        inside = [[t.isoformat(), v] for t, v in rows if t - timedelta(hours=1) >= start]
        if inside:
            hourly[name] = inside
    available = [s for s in stations if s["name"] in hourly]
    links = {f["id"]: nearest(f, available) if f["nearest"] else None for f in records}
    return dict(unit="µg/m³", pollutant="PM2.5", label_counts=label_counts, hourly=hourly,
                nearest_observed=links, status="관측 있음" if hourly else "자료 없음")
