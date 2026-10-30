"""측정 사각지대 분석: 측정소 간 농도 차이, 대상 지점의 커버리지, 간이측정기 탐욕 입지 선정.

입력(data/samples): airkorea/stations_*.json, airkorea/month_*.json, 15108946(2021 측정소 일별),
  15080486(배출사업장), 15154811(복지시설, 위경도 뒤바뀜), 15159184(학교), 15097270(사업체: 학교 행정동 판정용)
출력: docs/generated/coverage.md, docs/figures/*.png
사용법: .venv/bin/python -I scripts/analyze_coverage.py        (--selftest: 거리·탐욕 함수 점검)
"""
import io
import json
import math
import sys
import zipfile
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "data" / "samples"
OUT_MD = ROOT / "docs" / "generated" / "coverage.md"
FIG = ROOT / "docs" / "figures"
RADII = (1.0, 2.0, 3.0)  # km. 공식 기준을 확인하지 못해 민감도로만 쓴다
K = 5  # 간이측정기 최대 대수
WEIGHTS = {"균등": {"배출사업장": 1, "복지시설": 1, "초등학교": 1},
           "취약시설2배": {"배출사업장": 1, "복지시설": 2, "초등학교": 2}}
CANDIDATE_TYPES = ("복지시설", "초등학교")  # 설치 후보지 = 공공 성격의 대상 지점


def haversine(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def greedy(demand, candidates, covered, r, k):
    """covered 에 없는 demand 를 반경 r 안에 가장 많이(가중치 합) 새로 포함하는 후보를 k번 고른다.
    demand: {id: (lat, lon, weight)}, candidates: {id: (lat, lon)}. 반환: [(후보 id, 새로 포함한 가중치)]"""
    reach = {c: {d for d, (la, lo, _) in demand.items() if haversine(cl, co, la, lo) <= r}
             for c, (cl, co) in candidates.items()}
    covered, picks = set(covered), []
    for _ in range(k):
        gain = {c: sum(demand[d][2] for d in reach[c] - covered) for c in candidates if c not in dict(picks)}
        if not gain:
            break
        best = max(sorted(gain), key=lambda c: gain[c])  # 동점이면 id 순
        if gain[best] == 0:
            break
        picks.append((best, gain[best]))
        covered |= reach[best]
    return picks


def selftest():
    assert abs(haversine(36, 127, 37, 127) - 111.2) < 0.1
    demand = {"a": (0, 0, 1), "b": (0, 0.01, 1), "c": (0, 1, 5)}
    cand = {"x": (0, 0.005), "y": (0, 1)}
    assert greedy(demand, cand, set(), 1.0, 2) == [("y", 5), ("x", 2)]
    assert greedy(demand, cand, {"c"}, 1.0, 2) == [("x", 2)]
    print("selftest ok")


# ---------- 데이터 읽기 ----------
def read_csv(path):
    import pandas as pd
    for enc in ("utf-8-sig", "cp949"):
        try:
            return pd.read_csv(path, dtype=str, encoding=enc)
        except UnicodeDecodeError:
            continue
    raise ValueError(path)


def one(pid):
    return next((S / pid).iterdir())


def load_points():
    import pandas as pd
    pts = []
    em = read_csv(one("15080486"))
    for _, r in em.iterrows():
        pts.append(("배출사업장", r["사업장명"], float(r["위도"]), float(r["경도"]), r["행정동이름"]))
    wf = read_csv(one("15154811"))
    for _, r in wf.iterrows():
        lat, lon = float(r["경도"]), float(r["위도"])  # 원본은 위도·경도 컬럼이 뒤바뀌어 있다(data_quality.md)
        assert 33 < lat < 39 and 124 < lon < 132, (r["시설명"], lat, lon)
        pts.append(("복지시설", r["시설명"], lat, lon, r["행정동명"]))
    sc = read_csv(one("15159184"))
    sc = sc[sc["소재지도로명주소"].fillna("").str.contains("대전광역시 유성구")
            & (sc["학교급구분"] == "초등학교") & (sc["운영상태"] == "운영")]
    # 학교에는 행정동이 없다: 같은 법정동 안에서 가장 가까운 사업체 좌표의 행정동을 쓴다
    z = zipfile.ZipFile(one("15097270"))
    biz = []
    for i in z.infolist():
        raw = z.read(i)
        try:
            biz.append(pd.read_csv(io.BytesIO(raw), dtype=str, encoding="utf-8-sig"))
        except UnicodeDecodeError:
            biz.append(pd.read_csv(io.BytesIO(raw), dtype=str, encoding="cp949"))
    biz = pd.concat(biz)
    biz = biz[(biz["기준연도"] == "2022") & (biz["기준월"].str.zfill(2) == "12")].dropna(subset=["위도", "경도"])
    biz = biz.assign(lat=biz["위도"].astype(float), lon=biz["경도"].astype(float))
    for _, r in sc.iterrows():
        lat, lon = float(r["위도"]), float(r["경도"])
        dong = r["소재지지번주소"].split()[2]
        same = biz[biz["법정동명"] == dong]
        near = min(same.itertuples(), key=lambda b: haversine(lat, lon, b.lat, b.lon))
        pts.append(("초등학교", r["학교명"], lat, lon, near.행정동명))
    return pts


def load_stations():
    st = []
    for f in sorted((S / "airkorea").glob("stations_*.json")):
        for it in json.loads(f.read_text())["items"]:
            # 측정소정보 API 의 dmX 는 위도, dmY 는 경도다
            st.append((it["stationName"], float(it["dmX"]), float(it["dmY"]), it["mangName"], it["year"]))
    return st


# ---------- 측정소 간 농도 차이 ----------
def variability():
    import pandas as pd
    lines = []
    d21 = read_csv(one("15108946"))
    for col, label in (("초미세먼지농도", "PM2.5"), ("미세먼지농도", "PM10")):
        w = d21.pivot_table(index="기준일자", columns="측정소이름", values=col, aggfunc="first").astype(float)
        rng = (w.max(axis=1) - w.min(axis=1)).dropna()
        corr = [w[a].corr(w[b]) for a, b in combinations(w.columns, 2)]
        lines.append(f"| 2021 일평균 ({len(w.columns)}곳) | {label} | {len(rng)}일 | {rng.mean():.1f} | {rng.median():.1f} | "
                     f"{(rng >= 10).mean():.0%} | {min(corr):.2f} ~ {max(corr):.2f} |")
    frames = {}
    for f in sorted((S / "airkorea").glob("month_*.json")):
        items = json.loads(f.read_text())["items"]
        frames[f.stem[6:]] = pd.DataFrame(items).set_index("dataTime")
    for col, label in (("pm25Value", "PM2.5"), ("pm10Value", "PM10")):
        w = pd.DataFrame({k: pd.to_numeric(v[col], errors="coerce") for k, v in frames.items()})
        rng = (w.max(axis=1) - w.min(axis=1)).dropna()
        corr = [w[a].corr(w[b]) for a, b in combinations(w.columns, 2)]
        lines.append(f"| 2026-10 시간별 ({len(w.columns)}곳) | {label} | {len(rng)}시간 | {rng.mean():.1f} | {rng.median():.1f} | "
                     f"{(rng >= 10).mean():.0%} | {min(corr):.2f} ~ {max(corr):.2f} |")
    g = pd.DataFrame({k: v["pm25Grade"] for k, v in frames.items()}).replace({"-": None})
    g = g.dropna(how="any")
    mixed = (g.nunique(axis=1) > 1).mean()
    pm25 = pd.DataFrame({k: pd.to_numeric(v["pm25Value"], errors="coerce") for k, v in frames.items()})
    return lines, mixed, len(g), pm25


# ---------- 그림 ----------
def plot_all(pts, st, results, pm25):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = "Noto Sans CJK KR"
    FIG.mkdir(parents=True, exist_ok=True)

    daily = pm25.copy()
    daily.index = pd_to_date(daily.index)
    daily = daily.groupby(level=0).mean()
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for c in daily.columns:
        ax.plot(daily.index, daily[c], marker="o", ms=3, lw=1.2, label=c)
    ax.set_title("측정소별 PM2.5 일평균 (에어코리아, 2026-09-30 ~ 10-30)")
    ax.set_ylabel("µg/m³")
    ax.legend(ncol=4, fontsize=8)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(FIG / "fig1_station_pm25.png", dpi=150)
    plt.close(fig)

    r = 2.0
    res = results[("균등", r)]
    fig, ax = plt.subplots(figsize=(7.5, 7.5))
    lats = [p[2] for p in pts]
    lons = [p[3] for p in pts]
    pad = 0.03
    for name, la, lo, mang, _ in st:
        if not (min(lats) - pad < la < max(lats) + pad and min(lons) - pad < lo < max(lons) + pad):
            continue
        circ = matplotlib.patches.Ellipse((lo, la), 2 * r / (111.32 * math.cos(la * math.pi / 180)), 2 * r / 110.57,
                                          fill=True, alpha=0.08, color="tab:blue")
        ax.add_patch(circ)
        ax.scatter(lo, la, marker="^", s=90, color="tab:blue", edgecolor="k", zorder=5)
        ax.annotate(name, (lo, la), xytext=(4, 4), textcoords="offset points", fontsize=8)
    style = {"배출사업장": ("s", "tab:red"), "복지시설": ("o", "tab:green"), "초등학교": ("D", "tab:orange")}
    for t, (m, c) in style.items():
        sel = [p for p in pts if p[0] == t]
        unc = [p for p in sel if p in res["uncovered_pts"]]
        cov = [p for p in sel if p not in res["uncovered_pts"]]
        ax.scatter([p[3] for p in cov], [p[2] for p in cov], marker=m, s=18, color=c, alpha=0.35)
        ax.scatter([p[3] for p in unc], [p[2] for p in unc], marker=m, s=30, color=c, edgecolor="k",
                   label=f"{t} (사각지대 {len(unc)}/{len(sel)})")
    for i, (cid, _) in enumerate(res["picks"][:3], 1):
        p = res["cand_pts"][cid]
        ax.scatter(p[3], p[2], marker="*", s=300, color="gold", edgecolor="k", zorder=6)
        ax.annotate(f"{i}순위 {p[1]}", (p[3], p[2]), xytext=(6, -12), textcoords="offset points", fontsize=8)
    ax.scatter([], [], marker="^", color="tab:blue", edgecolor="k", label="측정소 (반경 2km 음영)")
    ax.scatter([], [], marker="*", s=150, color="gold", edgecolor="k", label="간이측정기 추천 위치 (상위 3)")
    ax.set_title("유성구 측정 사각지대 (r = 2km, 테두리 = 사각지대 지점)")
    ax.set_xlabel("경도")
    ax.set_ylabel("위도")
    ax.set_aspect(1 / math.cos(36.37 * math.pi / 180))
    ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    fig.savefig(FIG / "fig2_blindspot_map.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4.5))
    for rr in RADII:
        res = results[("균등", rr)]
        total = res["total_w"]
        y = [res["base_w"] / total]
        for _, g in res["picks"]:
            y.append(y[-1] + g / total)
        ax.plot(range(len(y)), [v * 100 for v in y], marker="o", label=f"r = {rr:g}km")
    ax.set_xlabel("추가 설치한 간이측정기 대수")
    ax.set_ylabel("대상 지점 커버리지 (%)")
    ax.set_title("간이측정기 대수에 따른 커버리지 (가중치 균등)")
    ax.set_xticks(range(K + 1))
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / "fig3_coverage_gain.png", dpi=150)
    plt.close(fig)


def pd_to_date(idx):
    import pandas as pd
    # 에어코리아 dataTime 은 '24:00' 을 쓰기도 하므로 날짜 부분만 쓴다
    return pd.to_datetime([s[:10] for s in idx])


def main():
    pts = load_points()
    st = load_stations()
    lines = ["# 측정 사각지대 분석 결과 (scripts/analyze_coverage.py 자동 생성)", ""]

    var_lines, mixed, n_hours, pm25 = variability()
    lines += ["## 1. 측정소 간 농도 차이", "",
              "| 자료 | 항목 | 비교 시점 수 | 측정소 간 최대-최소 평균(µg/m³) | 중앙값 | 차이 10 이상 비율 | 측정소 쌍 상관계수 범위 |",
              "|---|---|---|---|---|---|---|"] + var_lines
    lines += ["", f"- 2026-10 시간별 자료에서 7개 측정소의 PM2.5 등급(API `pm25Grade`)이 서로 다른 시간의 비율: "
              f"{mixed:.0%} (모든 측정소에 등급이 있는 {n_hours}시간 기준)", ""]

    nearest = []
    for p in pts:
        d, name = min((haversine(p[2], p[3], s[1], s[2]), s[0]) for s in st)
        nearest.append((p, d, name))
    lines += ["## 2. 대상 지점별 가장 가까운 측정소까지의 거리", "",
              "| 유형 | 지점 수 | 평균(km) | 최대(km) | r=1km 밖 | r=2km 밖 | r=3km 밖 |", "|---|---|---|---|---|---|---|"]
    for t in ("배출사업장", "복지시설", "초등학교"):
        ds = [d for p, d, _ in nearest if p[0] == t]
        lines.append(f"| {t} | {len(ds)} | {sum(ds) / len(ds):.2f} | {max(ds):.2f} | "
                     + " | ".join(str(sum(d > r for d in ds)) for r in RADII) + " |")
    used = sorted({n for _, _, n in nearest})
    lines += ["", f"- 가장 가까운 측정소로 한 번이라도 선택된 측정소: {', '.join(used)}", ""]

    lines += ["## 3. 행정동별 사각지대 지점 수 (r = 2km)", "", "| 행정동 | 배출사업장 | 복지시설 | 초등학교 | 합계 |",
              "|---|---|---|---|---|"]
    dongs = sorted({p[4] for p in pts})
    rows = []
    for dg in dongs:
        c = [sum(1 for p, d, _ in nearest if p[4] == dg and p[0] == t and d > 2.0) for t in ("배출사업장", "복지시설", "초등학교")]
        rows.append((sum(c), dg, c))
    for tot, dg, c in sorted(rows, reverse=True):
        lines.append(f"| {dg} | {c[0]} | {c[1]} | {c[2]} | {tot} |")

    results = {}
    lines += ["", "## 4. 간이측정기 탐욕 입지 선정", ""]
    for wname, w in WEIGHTS.items():
        for r in RADII:
            demand = {i: (p[2], p[3], w[p[0]]) for i, p in enumerate(pts)}
            covered = {i for i, (p, d, _) in enumerate(nearest) if d <= r}
            cands = {i: (p[2], p[3]) for i, p in enumerate(pts) if p[0] in CANDIDATE_TYPES}
            picks = greedy(demand, cands, covered, r, K)
            total = sum(v[2] for v in demand.values())
            base = sum(demand[i][2] for i in covered)
            unc = {pts[i] for i in demand if i not in covered}
            results[(wname, r)] = dict(picks=picks, total_w=total, base_w=base, uncovered_pts=unc,
                                       cand_pts={i: pts[i] for i in cands})
            cum = base
            lines += [f"### 가중치 {wname}, r = {r:g}km (현재 커버리지 {base / total:.0%})", "",
                      "| 순위 | 설치 후보지 | 유형 | 행정동 | 새로 포함한 가중치 | 누적 커버리지 |", "|---|---|---|---|---|---|"]
            for k, (cid, g) in enumerate(picks, 1):
                cum += g
                p = pts[cid]
                lines.append(f"| {k} | {p[1]} | {p[0]} | {p[4]} | {g} | {cum / total:.0%} |")
            lines.append("")
    top3 = {key: tuple(pts[c][1] for c, _ in v["picks"][:3]) for key, v in results.items()}
    lines += ["## 5. 결과의 안정성", "", "| 가중치 | r | 상위 3곳 |", "|---|---|---|"]
    for (wname, r), names in top3.items():
        lines.append(f"| {wname} | {r:g}km | {' / '.join(names)} |")
    first_dongs = {pts[v['picks'][0][0]][4] for v in results.values() if v["picks"]}
    lines += ["", f"- 6개 조건에서 1순위로 뽑힌 위치의 행정동: {', '.join(sorted(first_dongs))}", ""]

    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    plot_all(pts, st, results, pm25)
    print("\n".join(lines))


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        main()
