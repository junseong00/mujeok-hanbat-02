"""간이측정기 입지 분석: 측정소 대표성 검증, 측정 사각지대, 탐욕 입지 선정.

1) 측정소 21곳(대전·세종)의 3개월 1시간 PM2.5 등급으로 '가까운 측정소가 주변을 대표하는가'를 검증한다.
2) 측정소는 사실상 같은 위치(STATION_R 이내)만 측정한다고 보고, 간이측정기는 생활권 반경 안을 대표한다고 본다.
3) 측정되지 않은 대상 지점을 가장 많이 포함하는 설치 후보지를 탐욕적으로 고른다.
입력(data/samples): airkorea/stations_*.json, airkorea/3month_*.json(ver=1.3), 15080486(배출사업장),
  15154811(복지시설, 위경도 뒤바뀜), 15159184(학교), 15097270(사업체: 학교 행정동 판정용)
출력: docs/generated/coverage.md, docs/figures/*.png
사용법: .venv/bin/python -I scripts/analyze_coverage.py        (--selftest: 거리·탐욕·r* 함수 점검)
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
STATION_R = 0.5  # km. 측정소가 '측정한다'고 인정하는 범위(사실상 같은 위치)
LOCAL_R = (0.5, 1.0)  # km. 생활권 반경: 간이측정기 값을 안내할 범위(정책 파라미터)
K = 5  # 간이측정기 최대 대수
WEIGHTS = {"균등": {"배출사업장": 1, "복지시설": 1, "초등학교": 1},
           "취약시설2배": {"배출사업장": 1, "복지시설": 2, "초등학교": 2}}
CANDIDATE_TYPES = ("복지시설", "초등학교")  # 설치 후보지 = 공공 성격의 대상 지점
YUSEONG_STATIONS = ("관평동", "구성동", "노은동", "상대동(대전)", "지족동")
BINS = (0, 2, 4, 6, 8, 10, 15, 20, 30, 60)
AGREE = (0.7, 0.8, 0.9)  # 등급 일치율 기준. 0.8 = 가장 가까운 측정소 등급이 10번 중 8번 맞는 거리
FIT_MAX_KM = 20.0  # 일치율-거리 직선 적합에 쓰는 최대 거리(유성구 규모)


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


def estimate_rstar(pairs, level, n_boot=1000, seed=0):
    """pairs: [(거리 km, 일치율)]. FIT_MAX_KM 이내 쌍에 일치율 = a + b·거리 를 최소제곱으로 맞추고
    일치율이 level 이 되는 거리를 r* 로 본다. 쌍을 복원추출한 부트스트랩으로 90% 구간을 낸다.
    r* 가 관측된 거리 범위 밖이면 None(추정 불가)을 돌려준다.
    ponytail: 직선 감소 가정. 가까운 쌍이 늘면 지수 감쇠 등 다른 형태도 비교할 것."""
    import random

    def fit(ps):
        n = len(ps)
        mx = sum(d for d, _ in ps) / n
        my = sum(a for _, a in ps) / n
        sxx = sum((d - mx) ** 2 for d, _ in ps)
        if sxx == 0:
            return None
        b = sum((d - mx) * (a - my) for d, a in ps) / sxx
        if b >= 0:
            return None  # 거리가 멀어져도 일치율이 줄지 않으면 r* 를 정의할 수 없다
        r = (level - (my - b * mx)) / b
        return r if min(d for d, _ in ps) <= r <= max(d for d, _ in ps) else None

    ps = [p for p in pairs if p[0] <= FIT_MAX_KM]
    point = fit(ps)
    rng = random.Random(seed)
    boots = [fit([rng.choice(ps) for _ in ps]) for _ in range(n_boot)]
    ok = sorted(r for r in boots if r is not None)
    lo, hi = (ok[int(0.05 * len(ok))], ok[int(0.95 * len(ok)) - 1]) if ok else (None, None)
    return point, lo, hi, len(ps), len(ok) / n_boot


def selftest():
    pairs = [(d, 1 - 0.05 * d) for d in (1, 2, 3, 5, 8, 12, 16)]
    point, lo, hi, n, ok = estimate_rstar(pairs, 0.8, n_boot=50)
    assert abs(point - 4.0) < 1e-9 and n == 7, point
    assert estimate_rstar([(d, 0.81) for d in (1, 5, 10)], 0.8, n_boot=10)[0] is None  # 평평하면 추정 불가
    assert estimate_rstar(pairs, 0.1, n_boot=10)[0] is None  # 관측 범위 밖이면 추정 불가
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


def load_hourly():
    """3개월 시간별 자료(ver=1.3). 반환: (1시간 PM2.5 등급 표, PM2.5 농도 표). 열 = 측정소, 행 = dataTime"""
    import pandas as pd
    grade, value = {}, {}
    for f in sorted((S / "airkorea").glob("3month_*.json")):
        name = f.stem[len("3month_"):]
        df = pd.DataFrame(json.loads(f.read_text())["items"]).drop_duplicates("dataTime").set_index("dataTime")
        grade[name] = pd.to_numeric(df["pm25Grade1h"], errors="coerce")
        value[name] = pd.to_numeric(df["pm25Value"], errors="coerce")
    return pd.DataFrame(grade), pd.DataFrame(value)


# ---------- 1. 측정소 대표성 ----------
def pair_stats(st, grade, value):
    import pandas as pd
    coords = {s[0]: (s[1], s[2]) for s in st}
    rows = []
    for a, b in combinations(sorted(grade.columns), 2):
        g = grade[[a, b]].dropna()
        v = value[[a, b]].dropna()
        if a not in coords or b not in coords or len(g) < 500:
            continue  # 좌표가 없거나 공통 시간이 너무 적은 쌍은 제외
        rows.append(dict(a=a, b=b, km=haversine(*coords[a], *coords[b]), agree=(g[a] == g[b]).mean(),
                         hours=len(g), corr=v[a].corr(v[b]), mad=(v[a] - v[b]).abs().mean()))
    return pd.DataFrame(rows).sort_values("km")


# ---------- 그림 ----------
def setup_plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = "Noto Sans CJK KR"
    FIG.mkdir(parents=True, exist_ok=True)
    return matplotlib, plt


def plot_all(pts, st, results, pairs, value):
    import pandas as pd
    matplotlib, plt = setup_plt()

    # 그림 1: 유성구 측정소 5곳의 PM2.5 일평균
    daily = value[[c for c in YUSEONG_STATIONS if c in value]].copy()
    daily.index = pd.to_datetime([s[:10] for s in daily.index])  # dataTime 은 '24:00' 을 쓰기도 한다
    daily = daily.groupby(level=0).mean()
    fig, ax = plt.subplots(figsize=(10, 4.5))
    for c in daily.columns:
        ax.plot(daily.index, daily[c], lw=1.2, label=c)
    ax.set_title(f"유성구 측정소 5곳의 PM2.5 일평균 (에어코리아, {daily.index.min():%Y-%m-%d} ~ {daily.index.max():%m-%d})")
    ax.set_ylabel("µg/m³")
    ax.legend(ncol=5, fontsize=8)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(FIG / "fig1_station_pm25.png", dpi=150)
    plt.close(fig)

    # 그림 4: 측정소 쌍의 거리와 1시간 등급 일치율
    fig, ax = plt.subplots(figsize=(8, 4.8))
    ax.scatter(pairs["km"], pairs["agree"] * 100, s=14, alpha=0.5, label="측정소 쌍 (210개)")
    cut = pd.cut(pairs["km"], BINS)
    m = pairs.groupby(cut, observed=True)["agree"].mean() * 100
    ax.plot([iv.mid for iv in m.index], m.values, marker="o", color="tab:red", label="거리 구간 평균")
    ax.axhline(80, ls="--", color="gray", lw=1)
    ax.annotate("80% 기준", (pairs["km"].max(), 80.5), fontsize=8, color="gray", ha="right")
    near = pairs.iloc[0]
    ax.annotate(f"{near.a}–{near.b} ({near.km:.1f}km)", (near.km, near.agree * 100), xytext=(8, 8),
                textcoords="offset points", fontsize=8)
    ax.set_xlabel("측정소 사이 거리 (km)")
    ax.set_ylabel("1시간 PM2.5 등급 일치율 (%)")
    ax.set_title("측정소 사이 거리와 1시간 PM2.5 등급 일치율 (대전·세종 21곳, 2026-08 ~ 10)")
    ax.set_ylim(60, 100)
    ax.legend(fontsize=8, loc="lower left")
    fig.tight_layout()
    fig.savefig(FIG / "fig4_distance_agreement.png", dpi=150)
    plt.close(fig)

    # 그림 2: 생활권 반경 1km 기준 측정 사각지대와 추천 위치
    r = 1.0
    res = results[("균등", r)]
    fig, ax = plt.subplots(figsize=(7.5, 7.5))
    lats, lons = [p[2] for p in pts], [p[3] for p in pts]
    pad = 0.02
    kx = 1 / (111.32 * math.cos(36.37 * math.pi / 180))
    ky = 1 / 110.57
    for name, la, lo, _, _ in st:
        if min(lats) - pad < la < max(lats) + pad and min(lons) - pad < lo < max(lons) + pad:
            ax.add_patch(matplotlib.patches.Ellipse((lo, la), 2 * STATION_R * kx, 2 * STATION_R * ky,
                                                    color="tab:blue", alpha=0.15))
            ax.scatter(lo, la, marker="^", s=90, color="tab:blue", edgecolor="k", zorder=5)
            ax.annotate(name, (lo, la), xytext=(4, 4), textcoords="offset points", fontsize=7, color="tab:blue")
    style = {"배출사업장": ("s", "tab:red"), "복지시설": ("o", "tab:green"), "초등학교": ("D", "tab:orange")}
    for t, (mk, c) in style.items():
        sel = [p for p in pts if p[0] == t]
        unc = [p for p in sel if p in res["uncovered_pts"]]
        cov = [p for p in sel if p not in res["uncovered_pts"]]
        ax.scatter([p[3] for p in cov], [p[2] for p in cov], marker=mk, s=16, color=c, alpha=0.3)
        ax.scatter([p[3] for p in unc], [p[2] for p in unc], marker=mk, s=26, color=c, edgecolor="k", lw=0.5,
                   label=f"{t} (사각지대 {len(unc)}/{len(sel)})")
    offsets = [(10, 10), (10, -16), (-60, 10)]
    for i, (cid, _) in enumerate(res["picks"][:3]):
        p = res["cand_pts"][cid]
        ax.add_patch(matplotlib.patches.Ellipse((p[3], p[2]), 2 * r * kx, 2 * r * ky, fill=False, ls="--",
                                                color="goldenrod", lw=1.2))
        ax.scatter(p[3], p[2], marker="*", s=320, color="gold", edgecolor="k", zorder=6)
        ax.annotate(f"{i + 1}순위 ({p[4]})", (p[3], p[2]), xytext=offsets[i], textcoords="offset points",
                    fontsize=9, fontweight="bold", bbox=dict(boxstyle="round", fc="white", alpha=0.8))
    ax.scatter([], [], marker="^", color="tab:blue", edgecolor="k", label=f"측정소 (반경 {STATION_R}km 음영)")
    ax.scatter([], [], marker="*", s=150, color="gold", edgecolor="k", label=f"간이측정기 추천 위치 (생활권 {r:g}km)")
    ax.set_xlim(min(lons) - pad, max(lons) + pad)
    ax.set_ylim(min(lats) - pad, max(lats) + pad)
    ax.set_title(f"유성구 측정 사각지대와 간이측정기 추천 위치 (생활권 반경 {r:g}km)")
    ax.set_xlabel("경도")
    ax.set_ylabel("위도")
    ax.set_aspect(kx / ky)
    ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    fig.savefig(FIG / "fig2_blindspot_map.png", dpi=150)
    plt.close(fig)

    # 그림 3: 대수별 커버리지
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for (wname, rr), res in results.items():
        if wname != "균등":
            continue
        y = [res["base_w"] / res["total_w"]]
        for _, g in res["picks"]:
            y.append(y[-1] + g / res["total_w"])
        ax.plot(range(len(y)), [v * 100 for v in y], marker="o", label=f"생활권 반경 {rr:g}km")
    ax.set_xlabel("추가 설치한 간이측정기 대수")
    ax.set_ylabel("측정되는 대상 지점 비율 (%)")
    ax.set_title("간이측정기 대수에 따른 커버리지 (가중치 균등)")
    ax.set_xticks(range(K + 1))
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / "fig3_coverage_gain.png", dpi=150)
    plt.close(fig)


def main():
    import pandas as pd
    pts = load_points()
    st = load_stations()
    grade, value = load_hourly()
    pairs = pair_stats(st, grade, value)
    lines = ["# 간이측정기 입지 분석 결과 (scripts/analyze_coverage.py 자동 생성)", ""]

    dist = grade.stack().value_counts(normalize=True).sort_index()
    names = {1: "좋음", 2: "보통", 3: "나쁨", 4: "매우나쁨"}
    lines += ["## 1. 측정소가 주변을 대표하는가", "",
              f"- 자료: 대전·세종 측정소 {grade.shape[1]}곳, {grade.index.min()} ~ {grade.index.max()} 시간별 "
              f"(에어코리아 ver=1.3 `pm25Grade1h`), 측정소 쌍 {len(pairs)}개",
              "- 1시간 PM2.5 등급 분포: " + ", ".join(f"{names.get(int(k), k)} {v:.1%}" for k, v in dist.items()), "",
              "| 측정소 사이 거리 | 쌍 수 | 1시간 등급 일치율 | 농도 상관계수 | 평균 절대 농도 차(µg/m³) |",
              "|---|---|---|---|---|"]
    cut = pd.cut(pairs["km"], BINS)
    for iv, g in pairs.groupby(cut, observed=True):
        lines.append(f"| {iv.left:g}~{iv.right:g}km | {len(g)} | {g.agree.mean():.0%} | {g['corr'].mean():.2f} | {g.mad.mean():.1f} |")
    lines += ["", "**가장 가까운 측정소 쌍**", "", "| 측정소 A | 측정소 B | 거리 | 1시간 등급 일치율 | 비교 시간 |", "|---|---|---|---|---|"]
    for _, p in pairs.head(5).iterrows():
        lines.append(f"| {p.a} | {p.b} | {p.km:.1f}km | {p.agree:.0%} | {p.hours} |")
    lines += ["", "**유성구 측정소별: 가장 가까운 다른 측정소와의 등급 일치율**", "",
              "| 유성구 측정소 | 가장 가까운 측정소 | 거리 | 등급이 다른 시간 비율 |", "|---|---|---|---|"]
    for s in YUSEONG_STATIONS:
        sub = pairs[(pairs.a == s) | (pairs.b == s)].iloc[0]
        other = sub.b if sub.a == s else sub.a
        lines.append(f"| {s} | {other} | {sub.km:.1f}km | {1 - sub.agree:.0%} |")
    lines += ["", f"**대표 반경 r\\* 추정** (FIT_MAX_KM={FIT_MAX_KM:g}km 이내 쌍에 직선 적합, 부트스트랩 1,000회)", "",
              "| 일치율 기준 | r\\* | 90% 구간 | 추정 가능한 부트스트랩 비율 |", "|---|---|---|---|"]
    for lv in AGREE:
        point, lo, hi, n, ok = estimate_rstar(list(zip(pairs.km, pairs.agree)), lv)
        txt = f"{point:.1f}km" if point is not None else "추정 불가"
        ci = f"{lo:.1f} ~ {hi:.1f}km" if lo is not None and ok >= 0.9 else "구간 불안정"
        lines.append(f"| {lv:.0%} | {txt} | {ci} | {ok:.0%} |")

    # 2. 측정 사각지대
    stations_xy = [(s[1], s[2]) for s in st]
    near = [min(haversine(p[2], p[3], la, lo) for la, lo in stations_xy) for p in pts]
    measured = {i for i, d in enumerate(near) if d <= STATION_R}
    lines += ["", "## 2. 측정 사각지대", "",
              f"측정소는 {STATION_R}km 이내 대상 지점만 측정한다고 본다.", "",
              "| 유형 | 지점 수 | 측정소 0.5km 이내 | 가장 가까운 측정소까지 평균 | 최대 |", "|---|---|---|---|---|"]
    for t in ("배출사업장", "복지시설", "초등학교"):
        idx = [i for i, p in enumerate(pts) if p[0] == t]
        ds = [near[i] for i in idx]
        lines.append(f"| {t} | {len(idx)} | {sum(i in measured for i in idx)} | {sum(ds) / len(ds):.2f}km | {max(ds):.2f}km |")
    lines += ["", "| 행정동 | 배출사업장 | 복지시설 | 초등학교 | 합계 |", "|---|---|---|---|---|"]
    rows = []
    for dg in sorted({p[4] for p in pts}):
        c = [sum(1 for i, p in enumerate(pts) if p[4] == dg and p[0] == t and i not in measured)
             for t in ("배출사업장", "복지시설", "초등학교")]
        rows.append((sum(c), dg, c))
    for tot, dg, c in sorted(rows, reverse=True):
        lines.append(f"| {dg} | {c[0]} | {c[1]} | {c[2]} | {tot} |")

    # 3. 탐욕 입지 선정
    results = {}
    lines += ["", "## 3. 간이측정기 탐욕 입지 선정", ""]
    for wname, w in WEIGHTS.items():
        for r in LOCAL_R:
            demand = {i: (p[2], p[3], w[p[0]]) for i, p in enumerate(pts)}
            cands = {i: (p[2], p[3]) for i, p in enumerate(pts) if p[0] in CANDIDATE_TYPES}
            picks = greedy(demand, cands, measured, r, K)
            total = sum(v[2] for v in demand.values())
            base = sum(demand[i][2] for i in measured)
            results[(wname, r)] = dict(picks=picks, total_w=total, base_w=base,
                                       uncovered_pts={pts[i] for i in demand if i not in measured},
                                       cand_pts={i: pts[i] for i in cands})
            cum = base
            lines += [f"### 가중치 {wname}, 생활권 반경 {r:g}km (현재 {base / total:.0%})", "",
                      "| 순위 | 설치 후보지 | 유형 | 행정동 | 새로 포함한 가중치 | 누적 커버리지 |", "|---|---|---|---|---|---|"]
            for k, (cid, g) in enumerate(picks, 1):
                cum += g
                p = pts[cid]
                lines.append(f"| {k} | {p[1]} | {p[0]} | {p[4]} | {g} | {cum / total:.0%} |")
            lines.append("")
    lines += ["## 4. 결과의 안정성", "", "| 가중치 | 생활권 반경 | 1~5순위 행정동 |", "|---|---|---|"]
    for (wname, r), v in results.items():
        lines.append(f"| {wname} | {r:g}km | {' / '.join(pts[c][4] for c, _ in v['picks'])} |")

    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    plot_all(pts, st, results, pairs, value)
    print("\n".join(lines))


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        main()
