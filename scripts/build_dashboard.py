"""유성구 측정기망 점검 화면(정적 HTML 한 장)을 만든다. 판정은 analyze_sensors.classify() 를 그대로 쓴다.

브라우저는 API를 부르지 않는다(인증키 노출 방지). 수집기가 저장한 단면으로 페이지를 다시 만들어 갱신한다.
사용법: .venv/bin/python -I scripts/build_dashboard.py [--since YYYYmmdd_HHMM] [--until YYYYmmdd_HHMM] [--prev SINCE:UNTIL]
        [--out PATH] [--tiles URL] [--check]
  --prev: 지난 점검 구간. 이상 의심 측정기마다 신규·계속을, 지난 점검의 이상 의심 가운데 벗어난 측정기를 해제로 표시한다(대전시의 수리·복구와는 다른 뜻).
  --check: 화면에 넣은 수치가 docs/generated/sensors.md 와 같은지 확인한다(--until 20261101_0455 일 때.
           --prev 를 주면 지난 점검 구간이 --until 20261101_0455 구간이어야 한다).
주소 뒤 해시: #flag=무보고&dong=관평동 (목록 거르기), &open=<측정기 ID> (보고 이력 펼치기), #notice (점검 통보문 초안 시안), #notice&demo (발표 녹화용 시연).
"""
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_sensors as az  # noqa: E402

ROOT = az.ROOT
OUT = ROOT / "docs" / "dashboard" / "index.html"  # Leaflet 1.9.4 는 docs/dashboard/vendor/ 에 둔다(오프라인 발표 대비)
TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"


def funnel(ys):
    return {"registered": len(ys), "reported": int((~ys["무보고"]).sum()),
            "effective": int((~ys["이상 의심"]).sum()), "suspect": int(ys["이상 의심"].sum())}


def span(long):
    return {"start": f"{long['stamp'].min():%Y-%m-%d %H:%M}", "end": f"{long['stamp'].max():%Y-%m-%d %H:%M}",
            "snaps": int(long["snap"].nunique())}


def payload(until=None, since=None, prev=None):
    long = az.load_snapshots(until, since)
    out, ok, stalled, gaps = az.classify(long)
    ys = out[out["dong"].isin(az.YUSEONG)]
    old = az.load_2022()
    pts = az.load_points()
    dong = az.dong_table(ys, old[old["구명"] == "유성구"], pts)
    low = dong.loc[dong["실효"] <= 1, "행정동"].tolist()
    cmp, before = None, set()
    if prev:  # 지난 점검과 비교: 판정 규칙은 같고 구간만 다르다
        plong = az.load_snapshots(prev[1], prev[0])
        pys = az.classify(plong)[0]
        pys = pys[pys["dong"].isin(az.YUSEONG)]
        before = set(pys.index[pys["이상 의심"]])
        pdong = az.dong_table(pys, old[old["구명"] == "유성구"], pts)
        cmp = {**span(plong), "funnel": funnel(pys), "low": pdong.loc[pdong["실효"] <= 1, "행정동"].tolist(),
               "recovered": [{"rid": r, "dong": pys.at[r, "dong"], "flags": [f for f in az.FLAGS if pys.at[r, f]]}
                             for r in sorted(before) if r in ys.index and not ys.at[r, "이상 의심"]],
               "gone": [r for r in sorted(before) if r not in ys.index]}
    st = az.load_stations()
    fac = az.designation(pts, low, st)
    used = set(fac["station"])
    sus = ys[ys["이상 의심"]].sort_values(["dong", "rate"])
    # 보고 이력 띠: 간격마다 r=보고, z=보고했으나 PM2.5 0(PM10>0), -=갱신 없음, x=허브 정지·수집 공백(판정 제외)
    changed, stamps, gap, hub_ok = az.intervals(long)
    rids = list(sus.index)
    z = (long.assign(z=(long["pm25"] == 0) & (long["pm10"] > 0))
         .pivot(index="snap", columns="rid", values="z").iloc[1:][rids].fillna(False).to_numpy(dtype=bool))
    code = np.where((gap | ~hub_ok).to_numpy()[:, None], "x",
                    np.where(changed[rids].to_numpy(), np.where(z, "z", "r"), "-"))
    strip = {rid: "".join(code[:, j]) for j, rid in enumerate(rids)}
    return {
        "period": {**span(long), "stalled": stalled, "gaps": gaps},
        "prev": cmp,
        "built": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "t": ((stamps - stamps.iloc[0]).dt.total_seconds() / 60).round(1).tolist(),  # 단면 시각(시작 기준 분)
        "funnel": funnel(ys),
        "flags": {f: int(ys[f].sum()) for f in az.FLAGS},
        "dongs": [{"dong": r["행정동"], "old": int(r["2022 목록"]), "reg": int(r["API 등록"]), "rep": int(r["보고"]),
                   "eff": int(r["실효"]), "nr": int(r["무보고"]), "zero": int(r["0 고착"]),
                   "school": int(r["초등학교"]), "welfare": int(r["복지시설"])} for _, r in dong.iterrows()],
        "suspects": [{"rid": rid, "dong": r["dong"], "flags": [f for f in az.FLAGS if r[f]],
                      "rate": round(float(r["rate"]), 3), "silence": int(r["max_silence"]),
                      "last": r["last_date"], "status": int(r["status"]), "strip": strip[rid],
                      "chg": ("계속" if rid in before else "신규") if prev else None}
                     for rid, r in sus.iterrows()],
        "facilities": [{"dong": r.dong, "type": r.type, "name": r.name, "lat": r.lat, "lon": r.lon,
                        "station": r.station, "km": r.km, "outside": r.outside == "예"} for r in fac.itertuples()],
        "stations": [{"name": n, "lat": la, "lon": lo, "gu": g} for n, la, lo, g in st
                     if n in used or g == "유성구"],
    }


def check(p):
    """화면 수치가 sensors.md 표와 같은지 확인한다."""
    md = az.OUT_MD.read_text(encoding="utf-8")
    f = p["prev"]["funnel"] if p["prev"] else p["funnel"]  # 비교 화면이면 지난 점검(첫 24시간) 수치를 대조한다
    for label, v in (("데이터허브 API 등록", f["registered"]), ("수집 기간에 1회 이상 보고", f["reported"]),
                     ("실효(이상 의심 아님)", f["effective"])):
        assert f"| {label} | {v} |" in md, (label, v)
    assert f"| 이상 의심(중복 제거) | {f['suspect']} |" in md, f["suspect"]
    assert len(p["suspects"]) == p["funnel"]["suspect"]
    if p["prev"]:
        cont = sum(s["chg"] == "계속" for s in p["suspects"])
        assert cont + len(p["prev"]["recovered"]) + len(p["prev"]["gone"]) == f["suspect"], "지난 점검 이상 의심 수가 맞지 않음"
    for d in [] if p["prev"] else p["dongs"]:
        row = f"| {d['dong']} | {d['old']} | {d['reg']} | {d['rep']} | {d['eff']} | {d['nr']} | {d['zero']} |"
        assert row in md, row
    for x in [] if p["prev"] else p["facilities"]:
        assert f"| {x['name']} | {x['station']} | {x['km']} |" in md, x["name"]
    for s in p["suspects"]:  # 띠의 보고 칸 수로 보고율을 다시 계산하면 판정에 쓴 보고율과 같아야 한다
        assert len(s["strip"]) == len(p["t"]) - 1, s["rid"]
        rep, n = s["strip"].count("r") + s["strip"].count("z"), len(s["strip"]) - s["strip"].count("x")
        assert round(rep / n, 3) == s["rate"], (s["rid"], rep, n, s["rate"])
    print(f"check ok: 퍼널 {f}, 동 {len(p['dongs'])}개, 지정표 {len(p['facilities'])}곳"
          + (f" / 현재 구간 퍼널 {p['funnel']}" if p["prev"] else ""))


def main(a):
    arg = lambda k: a[a.index(k) + 1] if k in a else None  # noqa: E731
    p = payload(arg("--until"), arg("--since"), arg("--prev") and arg("--prev").split(":"))
    if "--check" in a:
        check(p)
    out = Path(arg("--out") or OUT)
    out.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(p, ensure_ascii=False).replace("</", "<\\/")
    tiles = json.dumps(arg("--tiles") or TILES)
    out.write_text(TEMPLATE.replace("__DATA__", data).replace("__TILES__", tiles), encoding="utf-8")
    print(f"wrote {out}")


TEMPLATE = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>측정기망 점검</title>
<link rel="stylesheet" href="vendor/leaflet.css">
<script src="vendor/leaflet.js"></script>
<style>
:root {
  --bg: #f4f4f1; --surface: #fcfcfb; --ink: #0b0b0b; --ink2: #52514e; --muted: #85837d;
  --line: #e4e3de; --track: #dedcd5; --s1: #2a78d6; --s2: #eb6834; --warn-bg: #fdf1dc; --warn: #8a5a00;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink);
  font: 14px/1.5 "Noto Sans KR", "Noto Sans CJK KR", system-ui, sans-serif; }
header { background: var(--surface); border-bottom: 1px solid var(--line); padding: 18px 28px; }
header h1 { margin: 0; font-size: 20px; font-weight: 700; }
header p { margin: 4px 0 0; color: var(--ink2); font-size: 13px; }
main { padding: 20px 28px 32px; display: grid; gap: 16px; grid-template-columns: 1fr 1fr; max-width: 1440px; }
.card { background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 16px 18px; min-width: 0; }
.card h2 { margin: 0 0 2px; font-size: 15px; }
.card .sub { margin: 0 0 12px; color: var(--ink2); font-size: 12px; }
.wide { grid-column: 1 / -1; }
.kpis { display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; }
.kpi { background: var(--surface); border: 1px solid var(--line); border-radius: 8px; padding: 12px 16px; }
.kpi .v { font-size: 28px; font-weight: 700; font-variant-numeric: tabular-nums; }
.kpi .v small { font-size: 14px; font-weight: 400; color: var(--ink2); margin-left: 2px; }
.kpi .l { color: var(--ink2); font-size: 12px; }
.kpi .dl { color: var(--ink2); font-size: 11.5px; margin-top: 2px; font-variant-numeric: tabular-nums; }
.kpi.alert { background: var(--warn-bg); border-color: #f0d9a8; }
.kpi.alert .v, .kpi.alert .l { color: var(--warn); }
.dong { display: grid; grid-template-columns: 64px 1fr 74px 200px; align-items: center; gap: 10px; padding: 5px 0;
  border-bottom: 1px solid var(--line); font-size: 13px; }
.dong:last-child { border-bottom: 0; }
.dong { cursor: pointer; } .dong:hover { background: #f4f3ef; }
.dong.on { background: #eaf1fb; font-weight: 700; }
.bar { position: relative; height: 12px; }
.bar .reg { position: absolute; left: 0; top: 0; bottom: 0; background: var(--track); border-radius: 0 4px 4px 0; }
.bar .eff { position: absolute; left: 0; top: 0; bottom: 0; background: var(--s1); border-radius: 0 4px 4px 0; }
.num { font-variant-numeric: tabular-nums; text-align: right; color: var(--ink2); }
.num b { color: var(--ink); }
.tag { display: inline-block; font-size: 11px; padding: 1px 6px; border-radius: 4px; border: 1px solid var(--line);
  color: var(--ink2); margin-right: 3px; white-space: nowrap; }
.tag.act { background: var(--warn-bg); border-color: #f0d9a8; color: var(--warn); font-weight: 600; }
#map { height: 430px; border-radius: 6px; border: 1px solid var(--line); }
.leaflet-tile-pane { filter: grayscale(1) contrast(.85) brightness(1.08); }
.legend { display: flex; gap: 14px; flex-wrap: wrap; margin-top: 8px; font-size: 12px; color: var(--ink2); }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 4px; vertical-align: -1px; }
.legend i.sq { border-radius: 2px; background: var(--ink); }
.tools { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 10px; }
.tools select, .tools button, .tools label { font: inherit; font-size: 12px; }
.tools select, .tools button { padding: 4px 8px; border: 1px solid var(--line); border-radius: 6px; background: var(--surface); }
.tools button { cursor: pointer; margin-left: auto; background: var(--ink); color: #fff; border-color: var(--ink); }
.tools label { display: inline-flex; align-items: center; gap: 4px; padding: 3px 8px; border: 1px solid var(--line);
  border-radius: 999px; cursor: pointer; }
.scroll { max-height: 440px; overflow: auto; border: 1px solid var(--line); border-radius: 6px; }
table { border-collapse: collapse; width: 100%; font-size: 12.5px; }
th, td { padding: 6px 10px; text-align: left; border-bottom: 1px solid var(--line); white-space: nowrap; }
th { position: sticky; top: 0; background: #f0efea; font-weight: 600; color: var(--ink2); }
td.r, th.r { text-align: right; font-variant-numeric: tabular-nums; }
tr.row { cursor: pointer; } tr.row:hover td { background: #f4f3ef; }
tr.row td:first-child::before { content: "▸"; color: var(--muted); margin-right: 6px; }
tr.row.open td:first-child::before { content: "▾"; }
tr.det td { background: #f7f7f4; white-space: normal; padding: 8px 14px 10px 28px; }
.strip { display: block; width: 100%; }
.strip .c-r { fill: var(--s1); } .strip .c-z { fill: var(--s2); } .strip .c-n { fill: var(--track); }
.axis { position: relative; height: 16px; font-size: 11px; color: var(--muted); }
.axis span { position: absolute; transform: translateX(-50%); top: 2px; }
.axis span:first-child { transform: none; } .axis span:last-child { transform: translateX(-100%); }
.sw, .legend i.sw { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 4px; vertical-align: -1px; }
.sw.gap { background: var(--surface); border: 1px solid var(--muted); }
.dsum { font-size: 12px; color: var(--ink2); margin: 0 0 6px; }
#notice { display: none; }
body.notice main > :not(#notice) { display: none; }
body.notice #notice { display: block; }
.badge { display: inline-block; font-size: 11px; font-weight: 600; padding: 1px 7px; border-radius: 4px; margin-left: 6px;
  background: var(--warn-bg); color: var(--warn); border: 1px solid #f0d9a8; vertical-align: 2px; }
.nt { display: grid; grid-template-columns: 5fr 7fr; gap: 20px; }
.step { font-size: 13px; font-weight: 700; margin: 4px 0 8px; }
.step i { font-style: normal; display: inline-block; width: 18px; height: 18px; border-radius: 50%; background: var(--ink);
  color: #fff; font-size: 11px; text-align: center; line-height: 18px; margin-right: 6px; }
.sel { border: 1px solid var(--line); border-radius: 6px; }
.sel div { display: grid; grid-template-columns: 16px 132px 46px 1fr 34px; gap: 8px; align-items: center;
  padding: 4px 10px; border-bottom: 1px solid var(--line); font-size: 11.5px; }
.sel div:last-child { border-bottom: 0; }
.sel code { font-size: 11px; }
textarea { width: 100%; font: inherit; font-size: 13px; padding: 8px 10px; border: 1px solid var(--line); border-radius: 6px;
  background: #fff; resize: vertical; }
.btn { font: inherit; font-size: 12.5px; padding: 6px 12px; border-radius: 6px; border: 1px solid var(--line);
  background: var(--surface); cursor: pointer; }
.btn.pri { background: var(--ink); color: #fff; border-color: var(--ink); font-weight: 600; }
.paper { background: #fff; border: 1px solid var(--line); border-radius: 6px; padding: 20px 26px; font-size: 13.5px; line-height: 1.75; }
.paper p { margin: 0 0 6px; } .paper .hd { margin-bottom: 12px; padding-bottom: 10px; border-bottom: 1px solid var(--line); }
.paper .ind { padding-left: 1.6em; }
.paper mark, .key mark { background: #dbe8f8; color: inherit; padding: 0 2px; border-radius: 2px; }
.paper u, .key u { text-decoration: underline dotted var(--s2) 2px; text-underline-offset: 3px; }
.chk { margin-top: 10px; border: 1px solid var(--line); border-radius: 6px; padding: 8px 12px; font-size: 12.5px; }
.chk p { margin: 2px 0; } .chk .ok { color: #1f7a3a; font-weight: 700; } .chk .wa { color: var(--warn); font-weight: 700; }
.key { font-size: 12px; color: var(--ink2); margin: 8px 0 0; }
footer { padding: 0 28px 28px; color: var(--muted); font-size: 12px; max-width: 1440px; }
@media (max-width: 900px) { main { grid-template-columns: 1fr; padding: 16px; } .kpis { grid-template-columns: repeat(2, 1fr); }
  header, footer { padding-left: 16px; padding-right: 16px; } .dong { grid-template-columns: 56px 1fr 64px; } .dong .tags { display: none; } }
</style>
</head>
<body>
<header>
  <h1>유성구 미세먼지 측정기망 점검</h1>
  <p id="meta"></p>
</header>
<main>
  <section class="card wide" id="notice"></section>
  <div class="kpis wide" id="kpis"></div>
  <section class="card">
    <h2>행정동별 등록 대비 실효 측정기</h2>
    <p class="sub">회색: 데이터허브 API 등록 대수 · 파랑: 실효(이상 의심 아님) 대수. 실효 1대 이하인 동은 조치 대상입니다. 동을 누르면 아래 목록이 그 동으로 걸러집니다.</p>
    <div id="dongs"></div>
  </section>
  <section class="card">
    <h2>대체 정보원 지도 (실효 1대 이하인 동)</h2>
    <p class="sub">취약시설에서 가장 가까운 국가측정소까지 점선으로 잇습니다. 측정기는 API에 좌표가 없어 표시하지 않습니다.</p>
    <div id="map"></div>
    <div class="legend"><span><i style="background:var(--s1)"></i>초등학교</span><span><i style="background:var(--s2)"></i>노인·장애인 복지시설</span><span><i class="sq"></i>국가측정소(에어코리아)</span></div>
  </section>
  <section class="card wide">
    <h2 id="sus-title">이상 의심 측정기</h2>
    <p class="sub">판정은 겹칠 수 있습니다. 원인을 확인하지 않았으므로 '고장'이 아니라 '이상 의심'으로 표시합니다. 상태값(deviceStatus)은 코드표가 공개되지 않아 원값 그대로 보여 줍니다. 줄을 누르면 수집 기간의 보고 이력이 펼쳐집니다.</p>
    <p class="sub" id="rec" hidden></p>
    <div class="tools" id="tools"></div>
    <div class="scroll"><table id="sus"></table></div>
  </section>
  <section class="card wide">
    <h2>대체 정보원 지정표</h2>
    <p class="sub">실효 측정기가 복구되기 전까지 시설에 안내할 국가측정소입니다. 거리는 직선거리이며, 학교의 행정동은 인접 사업체 좌표로 추정했습니다.</p>
    <div class="scroll"><table id="des"></table></div>
  </section>
</main>
<footer id="foot"></footer>
<script>
const D = __DATA__;
const FLAGS = ["무보고", "저보고", "간헐", "0 고착", "이상값"];
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const P = D.period, F = D.funnel;
const low = D.dongs.filter(d => d.eff <= 1);

const V = D.prev;  // 지난 점검(없으면 null)
$("meta").textContent = `대전 스마트시티 데이터허브 미세먼지 API · 수집 기간 ${P.start} ~ ${P.end} (5분 간격 단면 ${P.snaps}장)` +
  (V ? ` · 지난 점검 ${V.start} ~ ${V.end}와 비교` : "") + ` · 화면 생성 ${D.built}`;

const delta = k => !V ? "" : `<div class="dl">지난 점검 ${V.funnel[k]}대 → ${F[k] === V.funnel[k] ? "변화 없음" : (F[k] > V.funnel[k] ? "+" : "−") + Math.abs(F[k] - V.funnel[k])}</div>`;
const kpi = (v, unit, l, cls = "", d = "") => `<div class="kpi ${cls}"><div class="v">${v}<small>${unit}</small></div><div class="l">${l}</div>${d}</div>`;
$("kpis").innerHTML =
  kpi(F.registered, "대", "API 등록 측정기", "", delta("registered")) +
  kpi(F.reported, "대", "수집 기간에 1회 이상 보고", "", delta("reported")) +
  kpi(F.effective, "대", `실효 측정기 (등록의 ${Math.round(100 * F.effective / F.registered)}%)`, "", delta("effective")) +
  kpi(F.suspect, "대", `이상 의심 (0 고착 ${D.flags["0 고착"]} · 무보고 ${D.flags["무보고"]})`, "", !V ? "" :
    `<div class="dl">신규 ${D.suspects.filter(s => s.chg === "신규").length} · 계속 ${D.suspects.filter(s => s.chg === "계속").length} · 해제 ${V.recovered.length}</div>`) +
  kpi(low.length, "곳", `조치 필요 동: ${low.map(d => d.dong).join(", ")}`, "alert",
    V ? `<div class="dl">지난 점검: ${V.low.join(", ") || "없음"}</div>` : "");

const maxReg = Math.max(...D.dongs.map(d => d.reg));
$("dongs").innerHTML = D.dongs.map(d => {
  const tags = [d.eff <= 1 ? '<span class="tag act">조치 필요</span>' : "",
    d.zero ? `<span class="tag">0 고착 ${d.zero}</span>` : "", d.nr ? `<span class="tag">무보고 ${d.nr}</span>` : ""].join("");
  return `<div class="dong" data-dong="${esc(d.dong)}" title="2022 목록 ${d.old}대(기기 단위 연결 불가) · 초등학교 ${d.school} · 복지시설 ${d.welfare}">
    <span>${esc(d.dong)}</span>
    <div class="bar"><div class="reg" style="width:${100 * d.reg / maxReg}%"></div><div class="eff" style="width:${100 * d.eff / maxReg}%"></div></div>
    <span class="num"><b>${d.eff}</b> / ${d.reg}대</span><span class="tags">${tags}</span></div>`;
}).join("");

// 지도: 시설과 가장 가까운 측정소
const map = L.map("map", {scrollWheelZoom: false});
L.tileLayer(__TILES__, {maxZoom: 18,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(map);
const st = Object.fromEntries(D.stations.map(s => [s.name, s]));
const pts = [], lay = [];
D.facilities.forEach(f => {
  const s = st[f.station];
  lay.push([f.dong, L.polyline([[f.lat, f.lon], [s.lat, s.lon]], {color: "#52514e", weight: 1.5, dashArray: "4 4", opacity: .7}).addTo(map), .7]);
  lay.push([f.dong, L.circleMarker([f.lat, f.lon], {radius: 6, color: "#fcfcfb", weight: 2, fillOpacity: 1,
    fillColor: f.type === "초등학교" ? "#2a78d6" : "#eb6834"})
   .bindTooltip(`${esc(f.name)}<br>${esc(f.dong)} · ${esc(f.station)} 측정소 ${f.km}km`).addTo(map), 1]);
  pts.push([f.lat, f.lon], [s.lat, s.lon]);
});
D.stations.forEach(s => {
  L.marker([s.lat, s.lon], {icon: L.divIcon({className: "", iconSize: [12, 12],
    html: '<div style="width:12px;height:12px;background:#0b0b0b;border:2px solid #fcfcfb;border-radius:2px"></div>'})})
   .bindTooltip(`${esc(s.name)} 측정소 (${esc(s.gu)})`, {permanent: true, direction: "right", offset: [6, 0]}).addTo(map);
});
map.fitBounds(pts, {padding: [24, 24]});
// 동 선택: 막대·목록 필터·지도를 맞춘다. 지도에서는 고른 동의 시설만 진하게 남기고(지정표 시설이 없는 동이면 모두 진하게) 그 범위로 맞춘다
function pick(d) {
  state.dong = d; $("fd").value = d; render();
  document.querySelectorAll(".dong").forEach(e => e.classList.toggle("on", e.dataset.dong === d));
  const fs = D.facilities.filter(f => f.dong === d);
  lay.forEach(([g, l, o]) => l.setStyle(!fs.length || g === d ? {opacity: o, fillOpacity: 1} : {opacity: o * .15, fillOpacity: .15}));
  map.fitBounds(fs.length ? fs.flatMap(f => [[f.lat, f.lon], [st[f.station].lat, st[f.station].lon]]) : pts, {padding: [24, 24]});
}
$("dongs").onclick = e => { const r = e.target.closest(".dong"); if (r) pick(r.dataset.dong === state.dong ? "" : r.dataset.dong); };

// 보고 이력 띠: 간격 i 는 단면 T[i] ~ T[i+1](분). 같은 상태가 이어지는 구간을 사각형 하나로 그린다
const T = D.t, SPAN = T[T.length - 1];
const [sh, sm] = P.start.slice(11).split(":").map(Number);
const clock = m => { const v = Math.round(sh * 60 + sm + m) % 1440; return `${String(v / 60 | 0).padStart(2, "0")}:${String(v % 60).padStart(2, "0")}`; };
const SL = {r: "보고", z: "보고(PM2.5 0)", "-": "갱신 없음"};
function strip(code, h) {
  let out = "";
  for (let i = 0, j; i < code.length; i = j) {
    for (j = i; j < code.length && code[j] === code[i]; j++);
    if (code[i] !== "x") out += `<rect class="c-${code[i] === "-" ? "n" : code[i]}" x="${T[i]}" width="${T[j] - T[i]}" height="${h}"><title>${clock(T[i])}–${clock(T[j])} ${SL[code[i]]}</title></rect>`;
  }
  return `<svg class="strip" viewBox="0 0 ${SPAN} ${h}" preserveAspectRatio="none" height="${h}">${out}</svg>`;
}
const axis = () => `<div class="axis">${[0, 360, 720, 1080, SPAN].map(m => `<span style="left:${100 * m / SPAN}%">${clock(m)}</span>`).join("")}</div>`;
const swatches = `<span><i class="sw" style="background:var(--s1)"></i>보고</span><span><i class="sw" style="background:var(--s2)"></i>보고했으나 PM2.5 0 (PM10 &gt; 0)</span>
  <span><i class="sw" style="background:var(--track)"></i>갱신 없음</span><span><i class="sw gap"></i>허브 전체 정지(판정 제외)</span>`;
const cnt = (s, c) => s.split(c).length - 1;

// 이상 의심 목록: 동·판정 필터와 점검표 CSV
const state = {dong: "", flags: new Set(), open: new Set(), fresh: false};
const nNew = D.suspects.filter(s => s.chg === "신규").length;
$("tools").innerHTML = `<select id="fd"><option value="">전체 행정동</option>${D.dongs.map(d => d.dong).sort()
  .map(d => `<option>${esc(d)}</option>`).join("")}</select>` +
  (V ? `<label><input type="checkbox" id="fnew">신규만 ${nNew}</label>` : "") +
  FLAGS.filter(f => D.flags[f]).map(f => `<label><input type="checkbox" value="${f}">${f} ${D.flags[f]}</label>`).join("") +
  `<button id="csv">점검표 CSV 내려받기</button>`;
if (V) {
  $("rec").hidden = false;
  $("rec").innerHTML = `지난 점검 이후 이상 의심이 해제된 측정기 ${V.recovered.length}대` +
    (V.recovered.length ? ": " + V.recovered.map(r => `${esc(r.rid)}(${esc(r.dong)}, 지난 판정 ${r.flags.join("·")})`).join(", ") : "") +
    (V.gone.length ? ` · API 목록에서 빠진 측정기 ${V.gone.length}대` : "");
}
const rows = () => D.suspects.filter(s => (!state.dong || s.dong === state.dong) && (!state.fresh || s.chg === "신규") &&
  (!state.flags.size || s.flags.some(f => state.flags.has(f))));
function render() {
  const r = rows();
  $("sus-title").textContent = `이상 의심 측정기 (${r.length} / ${D.suspects.length}대)`;
  $("sus").innerHTML = `<thead><tr><th>행정동</th><th>측정기 ID</th><th>판정</th>${V ? "<th>변화</th>" : ""}<th class="r">보고율</th>
    <th class="r">최장 무갱신</th><th>마지막 측정시각</th><th class="r">상태값</th></tr></thead><tbody>` +
    r.map(s => `<tr class="row${state.open.has(s.rid) ? " open" : ""}" data-rid="${esc(s.rid)}"><td>${esc(s.dong)}</td><td>${esc(s.rid)}</td><td>${s.flags.map(f => `<span class="tag">${f}</span>`).join("")}</td>${V ? `<td><span class="tag${s.chg === "신규" ? " act" : ""}">${s.chg}</span></td>` : ""}
      <td class="r">${Math.round(100 * s.rate)}%</td><td class="r">${s.rate ? s.silence + "분" : "-"}</td>
      <td>${esc(s.last)}</td><td class="r">${s.status}</td></tr>` + (!state.open.has(s.rid) ? "" : `<tr class="det"><td colspan="${V ? 8 : 7}">
      <p class="dsum">보고 이력 ${P.start} ~ ${P.end} · 보고 ${cnt(s.strip, "r") + cnt(s.strip, "z")}회${cnt(s.strip, "z") ? ` (그중 PM2.5 0 ${cnt(s.strip, "z")}회)` : ""} · 갱신 없음 ${cnt(s.strip, "-")}칸</p>
      ${strip(s.strip, 18)}${axis()}<div class="legend">${swatches}</div></td></tr>`)).join("") + "</tbody>";
}
$("sus").onclick = e => {
  const tr = e.target.closest("tr.row"); if (!tr) return;
  const id = tr.dataset.rid; state.open.has(id) ? state.open.delete(id) : state.open.add(id); render();
};
$("fd").onchange = e => pick(e.target.value);
if (V) $("fnew").onchange = e => { state.fresh = e.target.checked; render(); };
$("tools").querySelectorAll("input[value]").forEach(i => i.onchange = () => {
  i.checked ? state.flags.add(i.value) : state.flags.delete(i.value); render(); });
$("csv").onclick = () => {
  const q = v => `"${String(v).replace(/"/g, '""')}"`;
  const lines = [["행정동", "측정기ID", "판정", ...(V ? ["변화"] : []), "보고율", "최장무갱신분", "마지막측정시각", "상태값"].join(",")]
    .concat(rows().map(s => [s.dong, s.rid, s.flags.join("/"), ...(V ? [s.chg] : []), s.rate, s.silence, s.last, s.status].map(q).join(",")));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["﻿" + lines.join("\n")], {type: "text/csv"}));
  a.download = `측정기점검표_${P.end.slice(0, 10)}.csv`; a.click();
};
// 주소 뒤에 #flag=무보고&dong=원신흥동(&new: 신규만) 처럼 붙이면 거른 화면으로 열린다(공유·캡처용)
const h = new URLSearchParams(location.hash.slice(1));
if (h.get("dong")) pick(h.get("dong"));
h.getAll("flag").forEach(f => { state.flags.add(f); const i = $("tools").querySelector(`input[value="${f}"]`); if (i) i.checked = true; });
h.getAll("open").forEach(id => state.open.add(id));
if (V && h.has("new")) { state.fresh = true; $("fnew").checked = true; }
render();

// 점검 통보문 초안(시안): 대상과 수치는 판정 결과에서 채우고, 문장은 예시 문안이다. AI 생성은 아직 구현하지 않았다
function notice() {
  const sel = D.suspects.filter(s => low.some(d => d.dong === s.dong));
  const m = v => `<mark>${esc(v)}</mark>`, u = v => `<u>${v}</u>`;
  const has = f => sel.filter(s => s.flags.includes(f));
  const zero = has("0 고착"), nr = has("무보고");
  const dongs = low.map(d => `${m(d.dong)} ${m(d.reg)}대 중 ${m(d.reg - d.eff)}대`).join(", ");
  const nrText = nr.length ? ` 이 가운데 ${m(nr.length)}대(${nr.map(s => m(s.rid)).join(", ")})는 ${nr.map(s => m(s.last.slice(0, 16))).join(", ")} 이후 새 측정값을 보내지 않았습니다.` : "";
  const intent = "구즉동 먼저 쓰고, 고장 난 측정기들 현장 확인 요청.\n11월 말까지 회신 받기. 0 고착은 쉽게 설명.";
  const paper = `<div class="paper">
    <div class="hd"><p><b>수신</b> 대전광역시 스마트시티 담당 부서장</p>
    <p><b>제목</b> 스마트시티 미세먼지 측정기 이상 의심 기기 ${u("현장 확인")} 요청(${low.map(d => m(d.dong)).join("·")})</p></div>
    <p>1. 귀 부서의 노고에 감사드립니다.</p>
    <p>2. 우리 구는 대전 스마트시티 데이터허브의 미세먼지 API를 ${m(P.start)}부터 ${m(P.end)}까지 5분 간격으로 ${m(P.snaps)}회 확인했습니다.
      그 결과 ${dongs}가 이상 의심으로 판정되어, 실효 측정기가 각각 ${low.map(d => m(d.eff) + "대").join(", ")}뿐입니다.</p>
    <p>3. 이상 의심 측정기 ${m(sel.length)}대${zero.length === sel.length ? "는 모두" : ` 중 ${m(zero.length)}대는`} '0 고착'에 해당합니다. ${u("미세먼지(PM10) 값은 들어오는데 초미세먼지(PM2.5) 값만 계속 0으로 보고되는 상태입니다.")}${nrText}
      원인은 우리 구에서 확인하지 못했습니다.</p>
    <p>4. 이에 아래 측정기의 ${u("현장 확인")}과 원인 확인을 요청드리오니, 조치 결과를 ${u("2026. 11. 30.까지")} 회신하여 주시기 바랍니다.</p>
    <p class="ind">가. 대상: ${low.map(d => `${m(d.dong)} ${m(d.reg - d.eff)}대`).join(", ")} (붙임 1)</p>
    <p class="ind">나. 판정 근거: 측정기별 보고 이력 (붙임 2)</p>
    <p>붙임 1. 이상 의심 측정기 점검표 1부.<br><span style="padding-left:2.6em">2. 측정기별 보고 이력 1부. 끝.</span></p></div>`;
  $("notice").innerHTML = `<h2>점검 통보문 초안 작성<span class="badge">시안</span></h2>
    <p class="sub">AI 초안 기능은 시안입니다. 화면의 문장은 예시 문안이며, 대상 측정기와 수치는 판정 결과에서 채웁니다. AI는 판정을 바꾸지 않고 문장만 씁니다.</p>
    <div class="nt"><div>
      <p class="step"><i>1</i>대상 측정기 · 조치 필요 동의 이상 의심 ${sel.length}대</p>
      <div class="sel">${sel.map(s => `<div><input type="checkbox" checked><code>${esc(s.rid)}</code><span>${esc(s.dong)}</span>${strip(s.strip, 10)}<span class="num">${Math.round(100 * s.rate)}%</span></div>`).join("")}</div>
      <p class="key" style="display:flex;gap:12px;flex-wrap:wrap">${swatches}</p>
      <p class="step" style="margin-top:14px"><i>2</i>요청 사항 · 키워드나 거친 초안을 적습니다</p>
      <textarea rows="3">${esc(intent)}</textarea>
      <p style="margin:8px 0 0;display:flex;gap:8px;align-items:center"><button class="btn pri">AI 초안 작성</button>
        <span class="key" style="margin:0">요청 사항의 방향을 따르되, 수치와 대상은 판정 결과에서만 가져옵니다.</span></p>
    </div><div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
        <p class="step" style="margin:0"><i>3</i>초안 · 수정한 뒤 공문으로 보냅니다</p>
        <span style="display:flex;gap:6px"><button class="btn">다시 작성</button><button class="btn">복사</button></span></div>
      ${paper}
      <p class="key"><mark>파란 칸</mark> 판정 결과에서 채운 값 · <u>밑줄</u> 요청 사항을 반영한 부분</p>
      <div class="chk" id="chk"></div>
    </div></div>`;
  $("chk").innerHTML = `<p><span class="ok">✓</span> 수치와 측정기 ID ${$("notice").querySelectorAll(".paper mark").length}곳은 모두 판정 결과에서 채웠습니다.</p>
    <p><span class="ok">✓</span> 요청 사항 반영: 구즉동 먼저 · 현장 확인 요청 · 11월 말 회신 · 0 고착 쉬운 설명</p>
    <p><span class="wa">!</span> 요청 사항의 '고장'은 원인이 확인되지 않아 '이상 의심'으로 바꿔 썼습니다.</p>`;
  if (h.has("demo")) demo();
}
// 발표 녹화용 시연(#notice&demo): 요청 사항을 비워 두고, 'AI 초안 작성'을 누르면 같은 예시 문안을 문단 단위로 차례로 보여 준다. AI는 부르지 않는다
function demo() {
  const N = $("notice"), ta = N.querySelector("textarea");
  document.querySelector("header").style.display = "none";  // 통보문 카드 전체가 한 화면(1536×864)에 들어오게 한다
  ta.value = ""; ta.placeholder = "예: 구즉동 먼저, 현장 확인 요청, 11월 말 회신";
  const parts = [...N.querySelectorAll(".paper > .hd, .paper > p")], tail = [N.querySelector(".paper + p.key"), ...$("chk").children];
  [...parts, ...tail].forEach(e => e.style.visibility = "hidden");
  $("chk").style.visibility = "hidden";
  const tag = document.createElement("div");
  tag.textContent = "시연 화면(예시 문안)";
  tag.style.cssText = "position:fixed;right:18px;bottom:16px;padding:6px 12px;border-radius:6px;background:rgba(11,11,11,.78);color:#fff;font-size:13px;font-weight:600;z-index:9999";
  document.body.append(tag);
  N.querySelector(".btn.pri").onclick = () => {
    parts.forEach((e, i) => setTimeout(() => e.style.visibility = "visible", 400 + 450 * i));
    const t0 = 400 + 450 * parts.length;
    setTimeout(() => { $("chk").style.visibility = "visible"; }, t0);
    tail.forEach((e, i) => setTimeout(() => e.style.visibility = "visible", t0 + 500 * i));
  };
}
if (h.has("notice")) { document.body.classList.add("notice"); notice(); }

$("des").innerHTML = `<thead><tr><th>행정동</th><th>유형</th><th>시설명</th><th>안내할 국가측정소</th><th class="r">거리</th></tr></thead><tbody>` +
  D.facilities.map(f => `<tr><td>${esc(f.dong)}</td><td>${esc(f.type)}</td><td>${esc(f.name)}</td>
    <td>${esc(f.station)}${f.outside ? " (유성구 밖)" : ""}</td><td class="r">${f.km.toFixed(2)}km</td></tr>`).join("") + "</tbody>";

$("foot").innerHTML = `판정 규칙: 무보고(측정시각이 한 번도 바뀌지 않음), 저보고(보고율 0% 초과 50% 미만), 간헐(보고율 50% 이상이면서 30분 이상 연속 무갱신),
  0 고착(PM10이 0보다 큰 측정값의 95% 이상에서 PM2.5가 0), 이상값(미래 측정시각 또는 500µg/m³ 초과). 허브 전체가 멈춘 간격 ${P.stalled}개와 15분을 넘는 수집 공백 ${P.gaps}개는 보고율 계산에서 뺐습니다.<br>
  출처: 대전광역시 스마트시티 데이터허브, 한국환경공단 에어코리아(공공누리 제3유형), 유성구 노인 및 장애인 복지시설 현황, 한국교육시설안전원 초중등학교위치. 지도 © OpenStreetMap contributors.`;
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main(sys.argv[1:])
