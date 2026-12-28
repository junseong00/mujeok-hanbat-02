"""유성구 지도에 쓰는 SGIS 행정경계와 OpenFreeMap 배경을 로컬에 준비한다."""

import json, math, gzip
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from collections import defaultdict
import mapbox_vector_tile
from shapely.geometry import shape, box
from shapely import coverage_simplify, union_all

ROOT = Path(__file__).parent
CACHE = ROOT / "var"
CACHE.mkdir(mode=0o700, exist_ok=True)
Z = 12


def fetch(name, url):
    path = CACHE / name
    if not path.exists():
        with urlopen(
            Request(url, headers={"User-Agent": "YuseongAir/1.0 (Daejeon sensor dashboard)"}), timeout=30
        ) as r:
            data = r.read()
            path.write_bytes(gzip.decompress(data) if data.startswith(b"\x1f\x8b") else data)
    return path.read_bytes()


def geo(x, y):
    return ((x / 360 + 0.5) * 2**Z, (1 - math.asinh(math.tan(math.radians(y))) / math.pi) * 2 ** (Z - 1))


cx, cy = geo(127.332, 36.382)
scale = 1200 / (geo(0, 36.264)[1] - geo(0, 36.5004)[1])


def xy(x, y):
    return round((x - cx) * scale, 1), round((y - cy) * scale, 1)


def path(g, proj):
    if g.is_empty or "Point" in g.geom_type:
        return ""
    if hasattr(g, "geoms"):
        return "".join(path(part, proj) for part in g.geoms)
    if g.geom_type == "Polygon":
        return path(g.exterior, proj) + "".join(path(r, proj) for r in g.interiors)
    return (
        "M"
        + " ".join(f"{x:g},{y:g}" for x, y in (proj(*p) for p in g.coords))
        + ("Z" if g.is_ring else "")
    )


source = "https://raw.githubusercontent.com/vuski/admdongkor/master/ver20260701/HangJeongDong_ver20260701.geojson"
dongs = {
    f["properties"]["adm_nm"].split()[-1]: shape(f["geometry"])
    for f in json.loads(fetch("admin.geojson", source))["features"]
    if f["properties"]["sggnm"] == "유성구"
}
assert len(dongs) == 13
geoms = coverage_simplify(list(dongs.values()), 0.00029)
areas = {d: path(g, lambda x, y: xy(*geo(x, y))) for d, g in zip(dongs, geoms)}
for d, g in zip(dongs, geoms):
    print(d, xy(*geo(*g.centroid.coords[0])))
outline = path(union_all(geoms), lambda x, y: xy(*geo(x, y)))
base = defaultdict(list)
url = json.loads(fetch("planet.json", "https://tiles.openfreemap.org/planet"))["tiles"][0]


def tile(coord):
    x, y = coord
    raw = fetch(f"{x}-{y}.pbf", url.format(z=Z, x=x, y=y))
    return x, y, mapbox_vector_tile.decode(raw, default_options={"y_coord_down": True})


with ThreadPoolExecutor(max_workers=3) as pool:
    for x, y, layers in pool.map(tile, [(x, y) for x in range(3493, 3500) for y in range(1600, 1606)]):
        for l in ["landcover", "landuse", "water", "waterway", "transportation"]:
            if l not in layers:
                continue
            e = layers[l]["extent"]
            for f in layers[l]["features"]:
                c = f["properties"].get("class", "")
                if l == "transportation":
                    if c not in [
                        "motorway",
                        "trunk",
                        "primary",
                        "secondary",
                        "tertiary",
                        "minor",
                        "service",
                        "rail",
                    ]:
                        continue
                    group = (
                        "highway"
                        if c in ["motorway", "trunk"]
                        else "road"
                        if c in ["primary", "secondary"]
                        else "street"
                        if c != "rail"
                        else "rail"
                    )
                elif l in ("landcover", "landuse"):
                    if c not in [
                        "wood",
                        "forest",
                        "grass",
                        "park",
                        "recreation_ground",
                        "residential",
                        "industrial",
                        "farmland",
                        "cemetery",
                        "commercial",
                    ]:
                        continue
                    group = (
                        "park"
                        if c in ["wood", "forest", "grass", "park", "recreation_ground", "cemetery"]
                        else "urban"
                        if c != "farmland"
                        else "field"
                    )
                else:
                    group = l
                g = shape(f["geometry"])
                if not g.is_valid:
                    g = g.buffer(0)
                g = g.intersection(box(0, 0, e, e)).simplify(8)
                if g.length < 14:
                    continue
                base[group].append(path(g, lambda dx, dy: xy(x + dx / e, y + dy / e)))
out = {
    "areas": areas,
    "outline": outline,
    "base": {k: "".join(v) for k, v in base.items()},
    "scale": scale,
    "cx": cx,
    "cy": cy,
    "zoom": Z,
}
print({k: len(v) for k, v in out["base"].items()})
(ROOT / "public/map.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
