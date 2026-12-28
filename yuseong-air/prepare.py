"""팀 판정 함수와 시설 매칭을 그대로 사용해 대시보드용 점검 회차를 만든다."""

import json, sys, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REF = ROOT.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(REF / "scripts"))
import analyze_sensors as az
import build_dashboard as bd

windows = [("20261031_0505", "20261101_0455"), ("20261103_1721", "20261104_1717")]


def prepare():
    stations = az.load_stations()
    pts = az.load_points()
    facilities = json.loads(az.designation(pts, az.YUSEONG, stations).to_json(orient="records"))
    for f in facilities:
        f["name"] = " ".join(f["name"].split())
    all_hours = {
        p.stem[6:]: az.load_station(p.stem[6:]).sort_index()
        for p in (az.S / "airkorea").glob("month_*.json")
    }
    surveys = []
    for i, (a, b) in enumerate(windows):
        ref = bd.payload(b, a, windows[i - 1] if i else None)
        bd.check(ref)
        long = az.load_snapshots(b, a)
        verdict, valid, _, _ = az.classify(long)
        changed, stamps, gap, hub_ok = az.intervals(long)
        devices = []
        for rid, group in long[long.dong.isin(az.YUSEONG)].groupby("rid"):
            r = verdict.loc[rid]
            unique = group.drop_duplicates("date")
            positive = unique[unique.pm10 > 0]
            codes = "".join(
                "x" if skip else "r" if update else "-"
                for skip, update in zip(gap | ~hub_ok, changed[rid])
            )
            observations = [
                [t, int(pm), int(coarse), int(status)]
                for t, pm, coarse, status in group[["date", "pm25", "pm10", "status"]].itertuples(
                    index=False, name=None
                )
            ]
            assert abs(r.rate - codes.count("r") / valid) < 1e-10
            devices.append(
                dict(
                    id=rid,
                    dong=r.dong,
                    flags=[k for k in az.FLAGS if r[k]],
                    updates=codes.count("r"),
                    silence=int(r.max_silence),
                    positive=len(positive),
                    zero=int((positive.pm25 == 0).sum()),
                    last=r.last_date,
                    status=int(r.status),
                    codes=codes,
                    obs=observations,
                )
            )
        for dong in ref["dongs"]:
            members = [d for d in devices if d["dong"] == dong["dong"]]
            assert len(members) == dong["reg"] and sum(not d["flags"] for d in members) == dong["eff"]
        hourly = {}
        for name, values in all_hours.items():
            rows = values.loc[stamps.iloc[0] : stamps.iloc[-1]].dropna(subset=["pm25Value"])
            if len(rows):
                hourly[name] = [
                    [t.strftime("%Y-%m-%d %H:%M"), int(v.pm25Value)] for t, v in rows.iterrows()
                ]
        assert ref["funnel"]["effective"] == [70, 58][i]
        surveys.append(
            dict(
                **ref["period"],
                valid=valid,
                times=[t.strftime("%Y-%m-%d %H:%M") for t in stamps],
                districts=ref["dongs"],
                devices=devices,
                hourly=hourly,
            )
        )
    result = dict(
        surveys=surveys,
        facilities=facilities,
        stations=[dict(name=n, lat=lat, lon=lon, gu=gu) for n, lat, lon, gu in stations],
        commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REF, text=True).strip(),
    )
    target = ROOT / "public/data.json"
    target.write_text(json.dumps(result, separators=(",", ":"), ensure_ascii=False, allow_nan=False))
    print(target, len(facilities), [(p["valid"], list(p["hourly"])) for p in surveys])


if __name__ == "__main__":
    prepare()
