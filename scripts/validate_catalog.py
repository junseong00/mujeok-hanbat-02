"""data_catalog/*.csv 가 spec 의 컬럼·허용값 규칙을 지키는지 검사한다.

허용값의 단일 기준은 이 파일이다. spec.md 는 여기를 가리킨다.
사용법: python scripts/validate_catalog.py [catalog_dir]   (기본: data_catalog)
        python scripts/validate_catalog.py --selftest
"""
import csv
import re
import sys
import tempfile
from collections import Counter
from datetime import date
from pathlib import Path

DATASET_COLS = [
    # 기본 항목: 모든 행
    "dataset_id", "title", "category", "provider", "provider_class", "portal", "source_url",
    "description", "format", "reference_date", "last_updated", "spatial_unit", "auth_required",
    "license", "yuseong_filter", "access_status", "stale", "same_as", "found_via", "slot", "notes",
    # 심화 항목: 대표 데이터셋만 실측, 나머지는 공식 메타데이터에 있을 때만 채우고 없으면 UNKNOWN
    "key_columns", "row_count", "time_range", "quality_notes",
]
OPTIONAL = {"same_as", "slot", "notes"}  # 빈 칸 허용

VERIFICATION_COLS = ["dataset_id", "attempted_at", "method", "result_status", "http_status",
                     "user_agent", "evidence", "note"]
PORTAL_COLS = ["portal_id", "name", "url", "operator", "scope", "access_method", "auth_required",
               "robots_note", "surveyed_at", "notes"]

CATEGORY = {"공공행정", "과학기술", "교육", "교통물류", "국토관리", "농축수산", "문화관광", "법률",
            "보건의료", "사회복지", "산업고용", "식품건강", "재난안전", "재정금융", "통일외교안보",
            "환경기상", "UNKNOWN"}
PROVIDER_CLASS = {"YUSEONG_PROVIDED", "YUSEONG_EXTRACTED", "UNKNOWN"}
FORMAT = {"CSV", "XLSX", "XLS", "JSON", "XML", "PDF", "HWP", "ZIP", "SHP", "API", "HTML", "OTHER", "UNKNOWN"}
SPATIAL_UNIT = {"시도", "시군구", "행정동", "법정동", "집계구", "좌표", "주소", "지점", "격자", "UNKNOWN"}
AUTH = {"NONE", "DATA_API", "KOSIS_API", "SGIS_API", "KMA_API", "LOGIN", "OTHER", "UNKNOWN"}
ACCESS_STATUS = {"DISCOVERED", "DOCS_VERIFIED", "SAMPLE_OK", "NEED_AUTH", "RESTRICTED", "FAILED"}
STALE = {"Y", "N", "UNKNOWN"}
FOUND_VIA = {"LIST_API", "GOVAPIATLAS", "PORTAL_BROWSE", "PORTAL_SEARCH", "USER_PROVIDED"}
SLOT = {"1", "2", "3", "4", "5"}
METHOD = {"DOCS", "FILE_DOWNLOAD", "API_CALL", "MANUAL_DOWNLOAD"}
USER_AGENT = {"PROJECT", "BROWSER", "NONE"}
THIRD_PARTY = {"govapiatlas"}  # 제3자 색인: portals.csv 에는 올리되 데이터셋의 portal 이 될 수 없다
SCOPE = {"유성구", "대전시", "전국"}
ACCESS_METHOD = {"API", "FILE", "WEB"}

_today = date.today()
STALE_CUTOFF = _today.replace(year=_today.year - 2).isoformat()  # 2년 전 오늘
DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")
DATASET_ID = re.compile(r"^[a-z0-9-]+:\S+$")
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?\+09:00$")


def read(path, cols, errors):
    if not path.exists():
        errors.append(f"{path.name}: 파일 없음")
        return []
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != cols:
            errors.append(f"{path.name}: 컬럼 순서/이름 불일치\n  기대: {cols}\n  실제: {reader.fieldnames}")
            return []
        return list(reader)


def check_enum(errors, where, col, value, allowed, multi=False):
    values = value.split(";") if multi else [value]
    bad = [v for v in values if v not in allowed]
    if bad:
        errors.append(f"{where} {col}={value!r}: 허용값 아님 {bad}")


def validate(catalog_dir):
    errors = []
    d = Path(catalog_dir)
    portals = read(d / "portals.csv", PORTAL_COLS, errors)
    datasets = read(d / "datasets.csv", DATASET_COLS, errors)
    verifs = read(d / "verification.csv", VERIFICATION_COLS, errors)

    portal_ids = {p["portal_id"] for p in portals}
    for i, p in enumerate(portals, 2):
        w = f"portals.csv:{i}"
        for c in PORTAL_COLS:
            if c != "notes" and not p[c].strip():
                errors.append(f"{w} {c}: 빈 값 (모르면 UNKNOWN)")
        check_enum(errors, w, "scope", p["scope"], SCOPE)
        check_enum(errors, w, "access_method", p["access_method"], ACCESS_METHOD, multi=True)
        check_enum(errors, w, "auth_required", p["auth_required"], AUTH, multi=True)

    ids = Counter(r["dataset_id"] for r in datasets)
    for dup in [k for k, n in ids.items() if n > 1]:
        errors.append(f"datasets.csv dataset_id 중복: {dup}")
    for i, r in enumerate(datasets, 2):
        w = f"datasets.csv:{i}({r['dataset_id']})"
        for c in DATASET_COLS:
            if c not in OPTIONAL and not r[c].strip():
                errors.append(f"{w} {c}: 빈 값 (모르면 UNKNOWN)")
        if not DATASET_ID.match(r["dataset_id"]):
            errors.append(f"{w} dataset_id 형식은 '<portal>:<원본ID>'")
        if r["portal"] not in portal_ids:
            errors.append(f"{w} portal={r['portal']!r}: portals.csv 에 없음")
        if r["portal"] in THIRD_PARTY:
            errors.append(f"{w} portal={r['portal']!r}: 제3자 색인은 공식 포털이 아님")
        check_enum(errors, w, "category", r["category"], CATEGORY)
        check_enum(errors, w, "provider_class", r["provider_class"], PROVIDER_CLASS)
        check_enum(errors, w, "format", r["format"], FORMAT, multi=True)
        check_enum(errors, w, "spatial_unit", r["spatial_unit"], SPATIAL_UNIT, multi=True)
        check_enum(errors, w, "auth_required", r["auth_required"], AUTH, multi=True)
        check_enum(errors, w, "access_status", r["access_status"], ACCESS_STATUS)
        check_enum(errors, w, "stale", r["stale"], STALE)
        check_enum(errors, w, "found_via", r["found_via"], FOUND_VIA, multi=True)
        if r["slot"]:
            check_enum(errors, w, "slot", r["slot"], SLOT, multi=True)
        for c in ("reference_date", "last_updated"):
            if r[c] != "UNKNOWN" and not DATE.match(r[c]):
                errors.append(f"{w} {c}={r[c]!r}: YYYY, YYYY-MM, YYYY-MM-DD, UNKNOWN 중 하나")
        # STALE: 실측 기준일이 있으면 그것으로 판정한다(CONTEXT.md). 'YYYY'만 있으면 그해 1월로 본다.
        if r["reference_date"] != "UNKNOWN" and DATE.match(r["reference_date"]):
            expect = "Y" if r["reference_date"] < STALE_CUTOFF else "N"
            if r["stale"] != expect:
                errors.append(f"{w} stale={r['stale']}: reference_date={r['reference_date']} 기준 {expect} 이어야 함")
        if r["same_as"] and r["same_as"] not in ids:
            errors.append(f"{w} same_as={r['same_as']!r}: 존재하지 않는 dataset_id")

    latest = {}
    for i, v in enumerate(verifs, 2):
        w = f"verification.csv:{i}({v['dataset_id']})"
        if v["dataset_id"] not in ids:
            errors.append(f"{w} datasets.csv 에 없는 dataset_id")
        if not TIMESTAMP.match(v["attempted_at"]):
            errors.append(f"{w} attempted_at={v['attempted_at']!r}: YYYY-MM-DDTHH:MM[:SS]+09:00")
        check_enum(errors, w, "method", v["method"], METHOD)
        check_enum(errors, w, "result_status", v["result_status"], ACCESS_STATUS)
        check_enum(errors, w, "user_agent", v["user_agent"], USER_AGENT)
        if v["http_status"] and not v["http_status"].isdigit():
            errors.append(f"{w} http_status={v['http_status']!r}: 숫자 또는 빈 칸")
        if not v["evidence"].strip():
            errors.append(f"{w} evidence: 빈 값")
        prev = latest.get(v["dataset_id"])
        if prev is None or v["attempted_at"] >= prev["attempted_at"]:
            latest[v["dataset_id"]] = v

    for r in datasets:
        v = latest.get(r["dataset_id"])
        if v is None:
            errors.append(f"datasets.csv({r['dataset_id']}): verification.csv 에 시도 기록 없음")
        elif v["result_status"] != r["access_status"]:
            errors.append(f"datasets.csv({r['dataset_id']}): access_status={r['access_status']} 이 "
                          f"최근 시도 결과 {v['result_status']} 와 다름")

    print(f"portals={len(portals)} datasets={len(datasets)} verification={len(verifs)}")
    for col in ("provider_class", "access_status", "stale", "portal"):
        print(f"  {col}: {dict(Counter(r[col] for r in datasets))}")
    print(f"  slot: {dict(Counter(s for r in datasets for s in r['slot'].split(';') if s))}")
    return errors


def selftest():
    good = {c: "UNKNOWN" for c in DATASET_COLS} | {
        "dataset_id": "datagokr:15006814", "portal": "datagokr", "category": "보건의료",
        "provider_class": "YUSEONG_PROVIDED", "format": "CSV", "spatial_unit": "주소",
        "auth_required": "NONE", "access_status": "DOCS_VERIFIED", "stale": "N",
        "found_via": "LIST_API", "same_as": "", "slot": "1", "notes": "", "last_updated": "2026-08-12"}
    bad = good | {"dataset_id": "datagokr:1", "format": "csv", "same_as": "datagokr:999", "title": "",
                  "reference_date": "2021"}
    portal = {c: "UNKNOWN" for c in PORTAL_COLS} | {
        "portal_id": "datagokr", "scope": "전국", "access_method": "API;FILE", "auth_required": "DATA_API"}
    verif = {"dataset_id": "datagokr:15006814", "attempted_at": "2026-10-30T19:10:00+09:00",
             "method": "DOCS", "result_status": "DOCS_VERIFIED", "http_status": "200",
             "user_agent": "PROJECT", "evidence": "catalog json 200", "note": ""}
    with tempfile.TemporaryDirectory() as t:
        def write(name, cols, rows):
            with open(Path(t) / name, "w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, cols)
                w.writeheader()
                w.writerows(rows)
        write("portals.csv", PORTAL_COLS, [portal])
        write("verification.csv", VERIFICATION_COLS, [verif])
        write("datasets.csv", DATASET_COLS, [good])
        assert validate(t) == [], validate(t)
        write("datasets.csv", DATASET_COLS, [good, bad])
        errs = "\n".join(validate(t))
        for needle in ("format='csv'", "same_as='datagokr:999'", "title: 빈 값", "시도 기록 없음", "Y 이어야 함"):
            assert needle in errs, (needle, errs)
    print("selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
        sys.exit(0)
    errs = validate(sys.argv[1] if len(sys.argv) > 1 else "data_catalog")
    for e in errs:
        print("ERROR", e)
    print(f"{len(errs)} errors")
    sys.exit(1 if errs else 0)
