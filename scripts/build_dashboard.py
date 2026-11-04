"""유성구 측정기망 점검 화면(정적 HTML 한 장)을 만든다. 판정은 analyze_sensors.classify() 를 그대로 쓴다.

브라우저는 API를 부르지 않는다(인증키 노출 방지). 수집기가 저장한 단면으로 페이지를 다시 만들어 갱신한다.
사용법: .venv/bin/python -I scripts/build_dashboard.py [--since YYYYmmdd_HHMM] [--until YYYYmmdd_HHMM] [--out PATH] [--tiles URL] [--check]
  --check: 화면에 넣은 수치가 docs/generated/sensors.md 와 같은지 확인한다(--until 20261101_0455 일 때).
"""
import datetime as dt
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_sensors as az  # noqa: E402

ROOT = az.ROOT
OUT = ROOT / "docs" / "dashboard" / "index.html"  # Leaflet 1.9.4 는 docs/dashboard/vendor/ 에 둔다(오프라인 발표 대비)
TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"


def payload(until=None, since=None):
    long = az.load_snapshots(until, since)
    out, ok, stalled, gaps = az.classify(long)
    ys = out[out["dong"].isin(az.YUSEONG)]
    old = az.load_2022()
    pts = az.load_points()
    dong = az.dong_table(ys, old[old["구명"] == "유성구"], pts)
    low = dong.loc[dong["실효"] <= 1, "행정동"].tolist()
    st = az.load_stations()
    fac = az.designation(pts, low, st)
    used = set(fac["station"])
    sus = ys[ys["이상 의심"]].sort_values(["dong", "rate"])
    return {
        "period": {"start": f"{long['stamp'].min():%Y-%m-%d %H:%M}", "end": f"{long['stamp'].max():%Y-%m-%d %H:%M}",
                   "snaps": int(long["snap"].nunique()), "stalled": stalled, "gaps": gaps},
        "built": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "funnel": {"registered": len(ys), "reported": int((~ys["무보고"]).sum()),
                   "effective": int((~ys["이상 의심"]).sum()), "suspect": int(ys["이상 의심"].sum())},
        "flags": {f: int(ys[f].sum()) for f in az.FLAGS},
        "dongs": [{"dong": r["행정동"], "old": int(r["2022 목록"]), "reg": int(r["API 등록"]), "rep": int(r["보고"]),
                   "eff": int(r["실효"]), "nr": int(r["무보고"]), "zero": int(r["0 고착"]),
                   "school": int(r["초등학교"]), "welfare": int(r["복지시설"])} for _, r in dong.iterrows()],
        "suspects": [{"rid": rid, "dong": r["dong"], "flags": [f for f in az.FLAGS if r[f]],
                      "rate": round(float(r["rate"]), 3), "silence": int(r["max_silence"]),
                      "last": r["last_date"], "status": int(r["status"])} for rid, r in sus.iterrows()],
        "facilities": [{"dong": r.dong, "type": r.type, "name": r.name, "lat": r.lat, "lon": r.lon,
                        "station": r.station, "km": r.km, "outside": r.outside == "예"} for r in fac.itertuples()],
        "stations": [{"name": n, "lat": la, "lon": lo, "gu": g} for n, la, lo, g in st
                     if n in used or g == "유성구"],
    }


def check(p):
    """화면 수치가 sensors.md 표와 같은지 확인한다."""
    md = az.OUT_MD.read_text(encoding="utf-8")
    f = p["funnel"]
    for label, v in (("데이터허브 API 등록", f["registered"]), ("수집 기간에 1회 이상 보고", f["reported"]),
                     ("실효(이상 의심 아님)", f["effective"])):
        assert f"| {label} | {v} |" in md, (label, v)
    assert f"| 이상 의심(중복 제거) | {f['suspect']} |" in md, f["suspect"]
    assert len(p["suspects"]) == f["suspect"]
    for d in p["dongs"]:
        row = f"| {d['dong']} | {d['old']} | {d['reg']} | {d['rep']} | {d['eff']} | {d['nr']} | {d['zero']} |"
        assert row in md, row
    for x in p["facilities"]:
        assert f"| {x['name']} | {x['station']} | {x['km']} |" in md, x["name"]
    print(f"check ok: 퍼널 {f}, 동 {len(p['dongs'])}개, 지정표 {len(p['facilities'])}곳")


def main(a):
    arg = lambda k: a[a.index(k) + 1] if k in a else None  # noqa: E731
    p = payload(arg("--until"), arg("--since"))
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
.kpi.alert { background: var(--warn-bg); border-color: #f0d9a8; }
.kpi.alert .v, .kpi.alert .l { color: var(--warn); }
.dong { display: grid; grid-template-columns: 64px 1fr 74px 200px; align-items: center; gap: 10px; padding: 5px 0;
  border-bottom: 1px solid var(--line); font-size: 13px; }
.dong:last-child { border-bottom: 0; }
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
  <div class="kpis wide" id="kpis"></div>
  <section class="card">
    <h2>행정동별 등록 대비 실효 측정기</h2>
    <p class="sub">회색: 데이터허브 API 등록 대수 · 파랑: 실효(이상 의심 아님) 대수. 실효 1대 이하인 동은 조치 대상입니다.</p>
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
    <p class="sub">판정은 겹칠 수 있습니다. 원인을 확인하지 않았으므로 '고장'이 아니라 '이상 의심'으로 표시합니다. 상태값(deviceStatus)은 코드표가 공개되지 않아 원값 그대로 보여 줍니다.</p>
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

$("meta").textContent = `대전 스마트시티 데이터허브 미세먼지 API · 수집 기간 ${P.start} ~ ${P.end} (5분 간격 단면 ${P.snaps}장) · 화면 생성 ${D.built}`;

const kpi = (v, unit, l, cls = "") => `<div class="kpi ${cls}"><div class="v">${v}<small>${unit}</small></div><div class="l">${l}</div></div>`;
$("kpis").innerHTML =
  kpi(F.registered, "대", "API 등록 측정기") +
  kpi(F.reported, "대", "수집 기간에 1회 이상 보고") +
  kpi(F.effective, "대", `실효 측정기 (등록의 ${Math.round(100 * F.effective / F.registered)}%)`) +
  kpi(F.suspect, "대", `이상 의심 (0 고착 ${D.flags["0 고착"]} · 무보고 ${D.flags["무보고"]})`) +
  kpi(low.length, "곳", `조치 필요 동: ${low.map(d => d.dong).join(", ")}`, "alert");

const maxReg = Math.max(...D.dongs.map(d => d.reg));
$("dongs").innerHTML = D.dongs.map(d => {
  const tags = [d.eff <= 1 ? '<span class="tag act">조치 필요</span>' : "",
    d.zero ? `<span class="tag">0 고착 ${d.zero}</span>` : "", d.nr ? `<span class="tag">무보고 ${d.nr}</span>` : ""].join("");
  return `<div class="dong" title="2022 목록 ${d.old}대(기기 단위 연결 불가) · 초등학교 ${d.school} · 복지시설 ${d.welfare}">
    <span>${esc(d.dong)}</span>
    <div class="bar"><div class="reg" style="width:${100 * d.reg / maxReg}%"></div><div class="eff" style="width:${100 * d.eff / maxReg}%"></div></div>
    <span class="num"><b>${d.eff}</b> / ${d.reg}대</span><span class="tags">${tags}</span></div>`;
}).join("");

// 지도: 시설과 가장 가까운 측정소
const map = L.map("map", {scrollWheelZoom: false});
L.tileLayer(__TILES__, {maxZoom: 18,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(map);
const st = Object.fromEntries(D.stations.map(s => [s.name, s]));
const pts = [];
D.facilities.forEach(f => {
  const s = st[f.station];
  L.polyline([[f.lat, f.lon], [s.lat, s.lon]], {color: "#52514e", weight: 1.5, dashArray: "4 4", opacity: .7}).addTo(map);
  L.circleMarker([f.lat, f.lon], {radius: 6, color: "#fcfcfb", weight: 2, fillOpacity: 1,
    fillColor: f.type === "초등학교" ? "#2a78d6" : "#eb6834"})
   .bindTooltip(`${esc(f.name)}<br>${esc(f.dong)} · ${esc(f.station)} 측정소 ${f.km}km`).addTo(map);
  pts.push([f.lat, f.lon], [s.lat, s.lon]);
});
D.stations.forEach(s => {
  L.marker([s.lat, s.lon], {icon: L.divIcon({className: "", iconSize: [12, 12],
    html: '<div style="width:12px;height:12px;background:#0b0b0b;border:2px solid #fcfcfb;border-radius:2px"></div>'})})
   .bindTooltip(`${esc(s.name)} 측정소 (${esc(s.gu)})`, {permanent: true, direction: "right", offset: [6, 0]}).addTo(map);
});
map.fitBounds(pts, {padding: [24, 24]});

// 이상 의심 목록: 동·판정 필터와 점검표 CSV
const state = {dong: "", flags: new Set()};
$("tools").innerHTML = `<select id="fd"><option value="">전체 행정동</option>${[...new Set(D.suspects.map(s => s.dong))].sort()
  .map(d => `<option>${esc(d)}</option>`).join("")}</select>` +
  FLAGS.filter(f => D.flags[f]).map(f => `<label><input type="checkbox" value="${f}">${f} ${D.flags[f]}</label>`).join("") +
  `<button id="csv">점검표 CSV 내려받기</button>`;
const rows = () => D.suspects.filter(s => (!state.dong || s.dong === state.dong) &&
  (!state.flags.size || s.flags.some(f => state.flags.has(f))));
function render() {
  const r = rows();
  $("sus-title").textContent = `이상 의심 측정기 (${r.length} / ${D.suspects.length}대)`;
  $("sus").innerHTML = `<thead><tr><th>행정동</th><th>측정기 ID</th><th>판정</th><th class="r">보고율</th>
    <th class="r">최장 무갱신</th><th>마지막 측정시각</th><th class="r">상태값</th></tr></thead><tbody>` +
    r.map(s => `<tr><td>${esc(s.dong)}</td><td>${esc(s.rid)}</td><td>${s.flags.map(f => `<span class="tag">${f}</span>`).join("")}</td>
      <td class="r">${Math.round(100 * s.rate)}%</td><td class="r">${s.rate ? s.silence + "분" : "-"}</td>
      <td>${esc(s.last)}</td><td class="r">${s.status}</td></tr>`).join("") + "</tbody>";
}
$("fd").onchange = e => { state.dong = e.target.value; render(); };
$("tools").querySelectorAll("input").forEach(i => i.onchange = () => {
  i.checked ? state.flags.add(i.value) : state.flags.delete(i.value); render(); });
$("csv").onclick = () => {
  const q = v => `"${String(v).replace(/"/g, '""')}"`;
  const lines = [["행정동", "측정기ID", "판정", "보고율", "최장무갱신분", "마지막측정시각", "상태값"].join(",")]
    .concat(rows().map(s => [s.dong, s.rid, s.flags.join("/"), s.rate, s.silence, s.last, s.status].map(q).join(",")));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["﻿" + lines.join("\n")], {type: "text/csv"}));
  a.download = `측정기점검표_${P.end.slice(0, 10)}.csv`; a.click();
};
// 주소 뒤에 #flag=무보고&dong=원신흥동 처럼 붙이면 거른 화면으로 열린다(공유·캡처용)
const h = new URLSearchParams(location.hash.slice(1));
if (h.get("dong")) { state.dong = h.get("dong"); $("fd").value = state.dong; }
h.getAll("flag").forEach(f => { state.flags.add(f); const i = $("tools").querySelector(`input[value="${f}"]`); if (i) i.checked = true; });
render();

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
