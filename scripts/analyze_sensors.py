"""스마트시티 측정기 진단: 보고율·이상 의심 판정, 퍼널, 동별 명목 대 실효, 공간 군집 검정, 국가측정소 인접 비교.

판정 규칙과 집계 방식은 .scratch/yuseong-data-catalog/spec.md 10절에 분석 전에 고정했다.
입력(data/samples): djhub/snapshots/*.json(5분 단면), 15111379(2022 목록), airkorea/month_*.json,
  대상 지점은 analyze_coverage.load_points() 를 그대로 쓴다.
출력: docs/generated/sensors.md
사용법: .venv/bin/python -I scripts/analyze_sensors.py [--until YYYYmmdd_HHMM]   (--selftest: 판정·검정 함수 점검)
"""
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_coverage as ac  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "data" / "samples"
OUT_MD = ROOT / "docs" / "generated" / "sensors.md"
YUSEONG = ("온천1동", "온천2동", "노은1동", "노은2동", "노은3동", "신성동", "전민동",
           "구즉동", "관평동", "원신흥동", "상대동", "진잠동", "학하동")
FLAGS = ("무보고", "저보고", "간헐", "0 고착", "이상값")
STATION_DONG = {"관평동": "관평동", "상대동(대전)": "상대동"}  # 측정소 이름 = API 행정동 이름인 경우만(spec 10.9)
N_PERM = 10_000
MAX_GAP_MIN = 15  # 수집기 간격: 정상 5분, 연속 실패 시 15분(spec 10.11)
TFMT = "%Y-%m-%d %H:%M:%S"  # API 측정시각 형식


# ---------- 판정 ----------
def classify(long):
    """long: snap, stamp, rid, date, pm25, pm10, status, dong (단면 × 측정기). 반환: 측정기별 판정 표."""
    D = long.pivot(index="snap", columns="rid", values="date")
    changed = D.ne(D.shift()).iloc[1:]
    stamps = long.groupby("snap")["stamp"].first()
    gap = (stamps.diff() > pd.Timedelta(minutes=MAX_GAP_MIN)).iloc[1:]  # 수집 공백 간격은 분자·분모 모두에서 뺀다
    hub_ok = changed.any(axis=1)  # 허브 전체가 멈춘 간격은 분모에서 뺀다
    valid = hub_ok & ~gap
    rate = changed[valid].sum() / valid.sum()

    # 같은 측정값이 단면마다 반복되므로 (rid, 측정시각)으로 중복 제거, 처음 관찰한 단면 시각을 남긴다
    uniq = long.sort_values("snap").drop_duplicates(["rid", "date"])
    t = pd.to_datetime(uniq["date"], format=TFMT, errors="coerce")
    pos = uniq["pm10"] > 0
    zero = (uniq["pm25"] == 0) & pos
    zfrac = zero.groupby(uniq["rid"]).sum() / pos.groupby(uniq["rid"]).sum().replace(0, np.nan)
    bad = (t > uniq["stamp"] + pd.Timedelta(seconds=60)) | (uniq["pm25"] > 500) | (uniq["pm10"] > 500)

    last = long[long["snap"] == long["snap"].max()].set_index("rid")
    out = pd.DataFrame({"dong": last["dong"], "status": last["status"], "last_date": last["date"],
                        "rate": rate, "zero_frac": zfrac})
    out["무보고"] = out["rate"] == 0
    out["저보고"] = (out["rate"] > 0) & (out["rate"] < 0.5)
    out["간헐"] = (out["rate"] >= 0.5) & (out["rate"] < 0.95)
    out["0 고착"] = out["zero_frac"].fillna(0) >= 0.95
    out["이상값"] = bad.groupby(uniq["rid"]).any().reindex(out.index, fill_value=False)
    out["이상 의심"] = out[list(FLAGS)].any(axis=1)
    return out, int(valid.sum()), int((~hub_ok & ~gap).sum()), int(gap.sum())


def cluster_test(dong, flag, n_perm=N_PERM, seed=0):
    """같은 동에서 둘 다 판정받은 측정기 쌍의 수(통계량)와 순열 p값."""
    codes = pd.factorize(np.asarray(dong))[0]
    k = np.bincount(codes)

    def stat(f):
        c = np.bincount(codes, weights=f, minlength=len(k))
        return float((c * (c - 1) / 2).sum())

    f = np.asarray(flag, dtype=float)
    obs = stat(f)
    rng = np.random.default_rng(seed)
    ge = sum(stat(rng.permutation(f)) >= obs for _ in range(n_perm))
    return obs, (ge + 1) / (n_perm + 1)


def selftest():
    st = pd.Timestamp("2026-10-31 10:00")
    rows = []
    # 단면 0~3. 단면 2는 허브 전체 정지(아무도 갱신 안 됨)
    dates = {"A": ["10:00", "10:05", "10:05", "10:10"],  # 정상: 허브 갱신 간격 2개 모두 보고
             "B": ["09:00", "09:00", "09:00", "09:00"],  # 무보고
             "C": ["10:00", "10:00", "10:00", "10:10"],  # 갱신 간격 2개 중 1개만 보고 → 간헐(50%)
             "D": ["10:00", "10:05", "10:05", "10:10"],  # 0 고착
             "E": ["10:00", "10:05", "10:05", "2059-01-01 00:00:00"]}  # 이상값(미래)
    for i in range(4):
        for rid, ds in dates.items():
            d = ds[i] if " " in ds[i] else f"2026-10-31 {ds[i]}:00"
            rows.append(dict(snap=i, stamp=st + pd.Timedelta(minutes=5 * i), rid=rid, date=d,
                             pm25=0 if rid == "D" else 10, pm10=20, status=0, dong="가" if rid in "AB" else "나"))
    out, ok, stalled, gaps = classify(pd.DataFrame(rows))
    assert (ok, stalled, gaps) == (2, 1, 0), (ok, stalled, gaps)
    assert out.loc["A", "rate"] == 1 and not out.loc["A", "이상 의심"]
    assert out.loc["B", "무보고"] and out.loc["C", "간헐"] and out.loc["C", "rate"] == 0.5
    assert out.loc["D", "0 고착"] and out.loc["E", "이상값"] and not out.loc["E", "무보고"]
    # 같은 동 3대가 모두 판정 → 쌍 3개, 흩어진 경우보다 p가 작아야 한다
    obs, p = cluster_test(["x"] * 3 + ["y"] * 3 + ["z"] * 3, [1, 1, 1, 0, 0, 0, 0, 0, 0], n_perm=2000)
    assert obs == 3 and p < 0.05, (obs, p)
    # 15분을 넘는 수집 공백 간격은 분자·분모에서 빠진다: B는 공백 간격에서만 갱신 → 보고율 0
    g = [dict(snap=i, stamp=st + pd.Timedelta(minutes=m), rid=r, date=f"2026-10-31 {d}:00", pm25=10, pm10=20,
              status=0, dong="가")
         for i, m in enumerate((0, 5, 40)) for r, d in (("A", ("10:00", "10:05", "10:40")[i]),
                                                        ("B", ("10:00", "10:00", "10:40")[i]))]
    out, ok, stalled, gaps = classify(pd.DataFrame(g))
    assert (ok, stalled, gaps) == (1, 0, 1) and out.loc["A", "rate"] == 1 and out.loc["B", "rate"] == 0
    print("selftest ok")


# ---------- 데이터 읽기 ----------
def load_snapshots(until=None):
    rows = []
    files = sorted((S / "djhub" / "snapshots").glob("*.json"))
    for i, f in enumerate(f for f in files if until is None or f.stem <= until):
        stamp = dt.datetime.strptime(f.stem, "%Y%m%d_%H%M")
        for x in json.loads(f.read_text())["resultList"]:
            rows.append((i, stamp, x["resource_id"], x["date"], x["valuePm25"], x["valuePm10"],
                         x["deviceStatus"], x["neighborhood"]))
    return pd.DataFrame(rows, columns=["snap", "stamp", "rid", "date", "pm25", "pm10", "status", "dong"])


def load_2022():
    return ac.read_csv(ac.one("15111379"))


def load_station(name):
    items = json.loads((S / "airkorea" / f"month_{name}.json").read_text())["items"]
    df = pd.DataFrame(items)
    # dataTime 은 해당 시각에 끝나는 1시간. '24:00' 은 다음 날 00:00 이다
    day = pd.to_datetime(df["dataTime"].str[:10])
    hour = df["dataTime"].str[11:13].astype(int)
    df["hour"] = day + pd.to_timedelta(hour, unit="h")
    for c in ("pm25Value", "pm10Value"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.drop_duplicates("hour").set_index("hour")[["pm25Value", "pm10Value"]]


# ---------- 출력 ----------
def md_table(df):
    cols = list(df.columns)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(lines)


def main(until=None):
    long = load_snapshots(until)
    out, ok, stalled, gaps = classify(long)
    ys = out[out["dong"].isin(YUSEONG)]
    old = load_2022()
    old_ys = old[old["구명"] == "유성구"]
    t0, t1 = long["stamp"].min(), long["stamp"].max()
    L = ["# 스마트시티 측정기 진단 결과 (scripts/analyze_sensors.py 자동 생성)", "",
         f"- 수집 기간: {t0:%Y-%m-%d %H:%M} ~ {t1:%Y-%m-%d %H:%M} (단면 {long['snap'].nunique()}장, 5분 간격)",
         f"- 단면 간격 {ok + stalled + gaps}개 중 허브 전체가 멈춘 간격 {stalled}개와 15분을 넘는 수집 공백 {gaps}개는 보고율 계산에서 뺐다.",
         "- 판정 규칙: spec.md 10절(분석 전 고정). 판정은 겹칠 수 있고, '이상 의심'은 하나 이상 해당한 측정기를 한 번만 센다.",
         "- '고장'이 아니라 '데이터 미제공·이상 의심'이다. 원인은 확인하지 않았다.", ""]

    # 1. 퍼널
    def funnel(o, n_old):
        return [n_old, len(o), int((~o["무보고"]).sum()), int((~o["이상 의심"]).sum())]
    fy, fa = funnel(ys, len(old_ys)), funnel(out, len(old))
    L += ["## 1. 퍼널", "",
          md_table(pd.DataFrame({"단계": ["2022 목록(15111379)", "데이터허브 API 등록", "수집 기간에 1회 이상 보고",
                                          "실효(이상 의심 아님)"], "유성구": fy, "대전 전체": fa})), "",
          f"- 2022 목록과 API 등록 대수의 차이(유성구 {fy[0] - fy[1]}대)는 'API에 없음(사유 미확인)'이다. 철거로 단정하지 않는다.",
          "- 데이터허브 API 자체가 측정망의 일부일 수 있다(2024 기사: 약 650대).", ""]

    # 2. 판정별 대수와 deviceStatus
    def counts(o):
        return [int(o[f].sum()) for f in FLAGS] + [int(o["이상 의심"].sum())]
    L += ["## 2. 판정별 대수와 deviceStatus", "",
          md_table(pd.DataFrame({"판정": list(FLAGS) + ["이상 의심(중복 제거)"],
                                 "유성구": counts(ys), "대전 전체": counts(out)})), "",
          "**마지막 단면의 deviceStatus별 판정 (대전 전체)**", ""]
    rows = []
    for s, g in out.groupby("status"):
        rows.append([s, len(g)] + counts(g))
    L += [md_table(pd.DataFrame(rows, columns=["deviceStatus", "대수"] + list(FLAGS) + ["이상 의심"])), "",
          f"- deviceStatus=0인데 이상 의심인 측정기: 유성구 {int((ys['이상 의심'] & (ys['status'] == 0)).sum())}대, "
          f"대전 전체 {int((out['이상 의심'] & (out['status'] == 0)).sum())}대", ""]

    # 3. 무보고 측정기의 마지막 보고 시점
    def months(o):
        return pd.to_datetime(o.loc[o["무보고"], "last_date"], format=TFMT, errors="coerce").dt.strftime("%Y-%m").value_counts()
    m = pd.DataFrame({"유성구": months(ys), "대전 전체": months(out)}).fillna(0).astype(int).sort_index()
    L += ["## 3. 무보고 측정기의 마지막 측정시각 (월별)", "",
          md_table(m.reset_index(names="월")), ""]
    # 탐색적(사전 고정 항목 아님): 같은 날 함께 멈춘 측정기 묶음
    nr = out[out["무보고"]].assign(day=lambda x: x["last_date"].str[:10])
    rows = [[day, len(g), ", ".join(f"{d} {n}" for d, n in g["dong"].value_counts().items())]
            for day, g in nr.groupby("day") if len(g) >= 5]
    if rows:
        L += ["**같은 날 5대 이상이 함께 멈춘 경우 (대전 전체, 탐색적)**", "",
              md_table(pd.DataFrame(rows, columns=["마지막 측정일", "대수", "행정동별 대수"])), ""]

    # 4. 동별 명목 대 실효
    pts = pd.DataFrame(ac.load_points(), columns=["type", "name", "lat", "lon", "dong"])
    tgt = pts.groupby(["dong", "type"]).size().unstack(fill_value=0)
    rows = []
    for d in YUSEONG:
        g = ys[ys["dong"] == d]
        rows.append([d, int((old_ys["행정동"] == d).sum()), len(g), int((~g["무보고"]).sum()),
                     int((~g["이상 의심"]).sum()), int(g["무보고"].sum()), int(g["0 고착"].sum())]
                    + [int(tgt.at[d, c]) if d in tgt.index and c in tgt.columns else 0
                       for c in ("초등학교", "복지시설", "배출사업장")])
    dong = pd.DataFrame(rows, columns=["행정동", "2022 목록", "API 등록", "보고", "실효", "무보고", "0 고착",
                                       "초등학교", "복지시설", "배출사업장"]).sort_values("실효")
    L += ["## 4. 행정동별 명목 대 실효", "",
          "2022 목록과 API는 기기 단위로 연결되지 않는다. 두 열은 서로 다른 시점의 독립된 대수이고, 같은 기기인지 확인할 수 없다.", "",
          md_table(dong), ""]
    low = dong.loc[dong["실효"] <= 1, "행정동"].tolist()
    fac = pts[pts["dong"].isin(low) & pts["type"].isin(["초등학교", "복지시설"])].sort_values(["dong", "type"])
    L += [f"**실효 측정기가 1대 이하인 동의 취약시설 ({', '.join(low)})**", "",
          md_table(fac[["dong", "type", "name"]].rename(columns={"dong": "행정동", "type": "유형", "name": "시설명"})), ""]

    # 5. 공간 군집 검정
    rows = []
    for f in ("0 고착", "무보고", "이상 의심"):
        obs, p = cluster_test(ys["dong"], ys[f])
        rows.append([f, int(ys[f].sum()), int(obs), f"{p:.4f}"])
    L += ["## 5. 공간 군집 검정 (유성구 API 측정기, 순열 10,000회)", "",
          "통계량: 같은 동에서 둘 다 해당 판정을 받은 측정기 쌍의 수. p값: 판정 표지를 무작위로 섞었을 때 관측값 이상인 비율.", "",
          md_table(pd.DataFrame(rows, columns=["판정", "해당 대수", "같은 동 쌍 수", "p값"])), ""]

    # 6. 국가측정소 인접 비교
    uniq = long.drop_duplicates(["rid", "date"]).copy()
    uniq["hour"] = pd.to_datetime(uniq["date"], format=TFMT, errors="coerce").dt.ceil("h")
    uniq = uniq.join(out[["0 고착", "이상 의심"]], on="rid")
    L += ["## 6. 국가측정소 인접 비교", "",
          "측정소 이름과 API 행정동 이름이 같은 곳만 비교한다(spec 10.9). 측정기 값은 해당 1시간 측정값의 측정기별 평균을 다시 중앙값으로 묶었다.", ""]
    for st_name, d in STATION_DONG.items():
        try:
            stn = load_station(st_name)
        except FileNotFoundError:
            L += [f"- {st_name}: 에어코리아 자료 없음", ""]
            continue
        u = uniq[(uniq["dong"] == d) & uniq["hour"].between(t0, t1)]

        def med(sel, col):
            return u[sel].groupby(["hour", "rid"])[col].mean().groupby("hour").median()
        tb = pd.DataFrame({"측정소 PM2.5": stn["pm25Value"], "측정소 PM10": stn["pm10Value"],
                           "실효 측정기 PM2.5": med(~u["이상 의심"], "pm25"),
                           "0 고착 측정기 PM2.5": med(u["0 고착"], "pm25"),
                           "0 고착 측정기 PM10": med(u["0 고착"], "pm10")})
        tb = tb[tb.index.isin(u["hour"].unique())].dropna(subset=["측정소 PM2.5"])
        n_eff, n_zero = int((~ys.loc[ys["dong"] == d, "이상 의심"]).sum()), int(ys.loc[ys["dong"] == d, "0 고착"].sum())
        L += [f"**{st_name} 측정소 ↔ {d} (실효 {n_eff}대, 0 고착 {n_zero}대, 비교 {len(tb)}시간)**", "",
              md_table(tb.round(1).reset_index(names="시각(끝)").assign(**{"시각(끝)": lambda x: x["시각(끝)"].dt.strftime("%m-%d %H시")})),
              ""]
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {OUT_MD.relative_to(ROOT)}: 유성구 퍼널 {fy}, 대전 퍼널 {fa}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--selftest"]:
        selftest()
    else:
        main(a[a.index("--until") + 1] if "--until" in a else None)
