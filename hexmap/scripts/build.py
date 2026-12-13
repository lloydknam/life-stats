"""대한민국 헥스 지도 데이터 빌드.

단계별로 build/ 에 중간 결과를 저장하고, 마지막에 data/map.json 을 만든다.
  python scripts/build.py [grid elev landcover climate pop rivers stats assemble | all]

헥스: 꼭짓점이 위로 향한(pointy-top) 정육각형, 폭(평행한 두 변 사이) 4 km, 넓이 ≈ 13.86 km².
좌표계: EPSG:5179(UTM-K, m) → km 로 바꿔 원점을 빼서 저장.
"""
import io, json, math, os, pathlib, re, sys, time, zipfile, urllib.request, urllib.parse

import numpy as np
import shapely
from shapely.geometry import shape, Polygon, Point, mapping
from shapely.ops import unary_union
from pyproj import Transformer

ROOT = pathlib.Path(__file__).resolve().parent.parent
B = ROOT / "build"
B.mkdir(exist_ok=True)
W_KM = float(os.environ.get("HEX_W", "4.0"))  # 헥스 폭(km), 전국 기본 격자 4km
R_KM = W_KM / math.sqrt(3)      # 중심~꼭짓점
HEX_AREA = W_KM * W_KM * math.sqrt(3) / 2
TO = Transformer.from_crs("EPSG:4326", "EPSG:5179", always_xy=True)
FROM = Transformer.from_crs("EPSG:5179", "EPSG:4326", always_xy=True)
ORIGIN = (700.0, 1400.0)        # km, 투영 좌표 원점 이동(대략 서남단)
UA = {"User-Agent": "korea-hexmap/1.0 (github.com/lloydknam)"}

SIDO = {"11": "서울", "21": "부산", "22": "대구", "23": "인천", "24": "광주", "25": "대전", "26": "울산",
        "29": "세종", "31": "경기", "32": "강원", "33": "충북", "34": "충남", "35": "전북", "36": "전남",
        "37": "경북", "38": "경남", "39": "제주"}
METRO = ["서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종"]


# 주요 지점(대략 좌표) — 아이콘 표시용
POI = [
    # 산: 이름, 위도, 경도, 높이
    ("peak", "한라산", 33.3617, 126.5292, 1947), ("peak", "지리산", 35.3369, 127.7306, 1915), ("peak", "설악산", 38.1194, 128.4656, 1708),
    ("peak", "덕유산", 35.8600, 127.7461, 1614), ("peak", "계방산", 37.7286, 128.4650, 1577), ("peak", "태백산", 37.0956, 128.9156, 1567),
    ("peak", "오대산", 37.7944, 128.5433, 1563), ("peak", "소백산", 36.9575, 128.4847, 1439), ("peak", "가야산", 35.8228, 128.1186, 1433),
    ("peak", "치악산", 37.3653, 128.0553, 1288), ("peak", "팔공산", 36.0167, 128.6953, 1192), ("peak", "무등산", 35.1342, 126.9886, 1187),
    ("peak", "월악산", 36.8889, 128.1067, 1097), ("peak", "속리산", 36.5433, 127.8706, 1058), ("peak", "계룡산", 36.3431, 127.2056, 845),
    ("peak", "북한산", 37.6586, 126.9778, 836), ("peak", "월출산", 34.7564, 126.7006, 809), ("peak", "금정산", 35.2836, 129.0567, 801),
    ("peak", "주왕산", 36.3958, 129.1569, 721), ("peak", "내장산", 35.4853, 126.8908, 763),
    # 공항
    ("air", "인천공항", 37.4602, 126.4407, 0), ("air", "김포공항", 37.5583, 126.7906, 0), ("air", "김해공항", 35.1795, 128.9382, 0),
    ("air", "제주공항", 33.5113, 126.4930, 0), ("air", "청주공항", 36.7166, 127.4991, 0), ("air", "대구공항", 35.8941, 128.6588, 0),
    ("air", "무안공항", 34.9914, 126.3828, 0), ("air", "광주공항", 35.1264, 126.8089, 0), ("air", "양양공항", 38.0613, 128.6692, 0),
    ("air", "여수공항", 34.8423, 127.6169, 0), ("air", "울산공항", 35.5935, 129.3518, 0), ("air", "포항경주공항", 35.9879, 129.4204, 0),
    ("air", "사천공항", 35.0886, 128.0703, 0), ("air", "군산공항", 35.9038, 126.6158, 0), ("air", "원주공항", 37.4381, 127.9604, 0),
    # 항만
    ("port", "부산항", 35.1040, 129.0420, 0), ("port", "부산신항", 35.0750, 128.8300, 0), ("port", "인천항", 37.4560, 126.6000, 0),
    ("port", "울산항", 35.5000, 129.3800, 0), ("port", "광양항", 34.9050, 127.6900, 0), ("port", "평택당진항", 36.9700, 126.8300, 0),
    ("port", "포항항", 36.0300, 129.3900, 0), ("port", "목포항", 34.7800, 126.3800, 0), ("port", "군산항", 35.9800, 126.6300, 0),
    ("port", "동해항", 37.4900, 129.1300, 0), ("port", "여수항", 34.7400, 127.7400, 0), ("port", "마산항", 35.1900, 128.5700, 0),
    ("port", "대산항", 37.0100, 126.4200, 0), ("port", "제주항", 33.5200, 126.5400, 0),
    # 원자력발전소
    ("nuke", "고리·새울", 35.3200, 129.2900, 0), ("nuke", "월성·신월성", 35.7100, 129.4750, 0), ("nuke", "한빛", 35.4150, 126.4200, 0),
    ("nuke", "한울·신한울", 37.0900, 129.3830, 0),
    # 댐
    ("dam", "소양강댐", 37.9450, 127.8150, 0), ("dam", "충주댐", 37.0040, 127.9930, 0), ("dam", "대청댐", 36.4770, 127.4810, 0),
    ("dam", "안동댐", 36.5850, 128.7700, 0), ("dam", "임하댐", 36.5370, 128.8900, 0), ("dam", "합천댐", 35.5300, 128.0150, 0),
    ("dam", "남강댐", 35.1650, 128.0350, 0), ("dam", "용담댐", 35.9450, 127.5250, 0), ("dam", "섬진강댐", 35.6200, 127.1600, 0),
    ("dam", "주암댐", 35.0600, 127.2400, 0), ("dam", "팔당댐", 37.5250, 127.2830, 0),
    # 바다 이름
    ("sea", "서 해", 36.3, 125.3, 0), ("sea", "동 해", 37.3, 130.3, 0), ("sea", "남 해", 34.15, 128.3, 0),
]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def get(url, timeout=120, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa
            log("  retry", i + 1, url, e)
            time.sleep(3 * (i + 1))
    raise RuntimeError("download failed: " + url)


def proj_km(lon, lat):
    x, y = TO.transform(lon, lat)
    return np.asarray(x) / 1000 - ORIGIN[0], np.asarray(y) / 1000 - ORIGIN[1]


def axial_round(x, y):
    """km 좌표 → 헥스 axial (q, r), 벡터 연산."""
    q = (math.sqrt(3) / 3 * x - y / 3) / R_KM
    r = (2 / 3 * y) / R_KM
    s = -q - r
    rq, rr, rs = np.round(q), np.round(r), np.round(s)
    dq, dr, ds = np.abs(rq - q), np.abs(rr - r), np.abs(rs - s)
    m1 = (dq > dr) & (dq > ds)
    m2 = (~m1) & (dr > ds)
    rq = np.where(m1, -rr - rs, rq)
    rr = np.where(m2, -rq - rs, rr)
    return rq.astype(np.int32), rr.astype(np.int32)


def center(q, r):
    return R_KM * math.sqrt(3) * (q + r / 2), R_KM * 1.5 * r


def hexpoly(q, r):
    cx, cy = center(q, r)
    return Polygon([(cx + R_KM * math.cos(math.radians(60 * i - 30)), cy + R_KM * math.sin(math.radians(60 * i - 30)))
                    for i in range(6)])


def to_km_geom(g):
    def tr(coords):
        a = np.asarray(coords)
        x, y = proj_km(a[:, 0], a[:, 1])
        return np.column_stack([x, y])
    return shapely.transform(g, lambda a: tr(a))


# ───────────────────────── 1. 격자 ─────────────────────────
def load_groups():
    src_p = B / "skorea-mun.json"
    if not src_p.exists():
        log("download municipalities")
        src_p.write_bytes(get("https://raw.githubusercontent.com/southkorea/southkorea-maps/master/kostat/2018/json/skorea-municipalities-2018-geo.json"))
    src = json.loads(src_p.read_text(encoding="utf-8"))
    groups = {}
    for f in src["features"]:
        code, name = f["properties"]["code"], f["properties"]["name"]
        sido = SIDO[code[:2]]
        m = re.match(r"^(.+시)(.+구)$", name)
        if m:
            name = m.group(1)
        if (sido, name) == ("경북", "군위군"):
            sido = "대구"
        elif (sido, name) == ("세종", "세종시"):
            name = "세종"
        elif (sido, name) == ("인천", "남구"):
            name = "미추홀구"
        g = shape(f["geometry"]).buffer(0)
        groups.setdefault(f"{sido}|{name}", []).append(g)
    return groups


def stage_grid():
    groups = load_groups()
    keys = list(groups)
    polys = [to_km_geom(unary_union(groups[k]).buffer(0)).simplify(0.03) for k in keys]
    log("regions", len(keys))
    land = unary_union(polys)
    minx, miny, maxx, maxy = land.bounds
    # 이웃나라(북한·일본) 땅 — '안개' 헥스
    nb = json.loads((ROOT / "scripts" / "ref" / "neighbors.json").read_text())
    foreign = unary_union([to_km_geom(shape(f["geometry"])) for f in nb["features"] if f["properties"]["a3"] != "KOR"])
    fminx, fminy, fmaxx, fmaxy = foreign.bounds
    pad = 40
    X0, Y0, X1, Y1 = minx - pad, miny - pad, maxx + pad, maxy + pad
    qs, rs = [], []
    r0, r1 = int(Y0 / (1.5 * R_KM)) - 2, int(Y1 / (1.5 * R_KM)) + 2
    for r in range(r0, r1 + 1):
        q0 = int((X0 / (R_KM * math.sqrt(3))) - r / 2) - 2
        q1 = int((X1 / (R_KM * math.sqrt(3))) - r / 2) + 2
        for q in range(q0, q1 + 1):
            qs.append(q); rs.append(r)
    hexes = [hexpoly(q, r) for q, r in zip(qs, rs)]
    log("candidates", len(hexes))
    tree = shapely.STRtree(polys)
    hi, pi = tree.query(hexes, predicate="intersects")
    areas = shapely.area(shapely.intersection(np.array(hexes, dtype=object)[hi], np.array(polys, dtype=object)[pi]))
    best = {}
    tot = {}
    for h, p, a in zip(hi, pi, areas):
        tot[h] = tot.get(h, 0) + a
        if a > best.get(h, (None, 0))[1]:
            best[h] = (p, a)
    TH = float(os.environ.get("HEX_LAND_TH", "0.50"))
    cells = {}
    for h, (p, a) in best.items():
        if tot[h] / HEX_AREA >= TH:
            cells[(qs[h], rs[h])] = int(p)
    # 섬 보정: 1 km² 넘는 섬인데 헥스가 하나도 없으면 중심 헥스 추가
    added = 0
    for p, g in enumerate(polys):
        for part in getattr(g, "geoms", [g]):
            if part.area < 0.6:
                continue
            c = part.representative_point()
            q, r = axial_round(np.array([c.x]), np.array([c.y]))
            k = (int(q[0]), int(r[0]))
            if k not in cells:
                cells[k] = p; added += 1
    # 독도
    dx, dy = proj_km(131.8648, 37.2415)
    q, r = axial_round(np.array([float(dx)]), np.array([float(dy)]))
    cells[(int(q[0]), int(r[0]))] = keys.index("경북|울릉군")
    log("land hexes", len(cells), "islands added", added)
    # 안개(이웃나라) 헥스
    fog = []
    fh = [i for i in range(len(hexes)) if (qs[i], rs[i]) not in cells]
    fhex = np.array([hexes[i] for i in fh], dtype=object)
    fa = shapely.area(shapely.intersection(fhex, foreign))
    for i, a in zip(fh, fa):
        if a / HEX_AREA >= 0.5:
            fog.append((qs[i], rs[i]))
    log("fog hexes", len(fog))
    # 지역별 대표점(인구 가중 전 임시)
    rep = {}
    for p, g in enumerate(polys):
        c = g.representative_point()
        rep[keys[p]] = [round(c.x, 2), round(c.y, 2)]
    out = {"keys": keys, "cells": [[int(q), int(r), int(p)] for (q, r), p in sorted(cells.items(), key=lambda t: (t[0][1], t[0][0]))],
           "fog": [[int(a), int(b)] for a, b in fog], "rep": rep, "areas": {keys[p]: round(g.area, 1) for p, g in enumerate(polys)}}
    (B / "grid.json").write_text(json.dumps(out, ensure_ascii=False))


def load_grid():
    g = json.loads((B / "grid.json").read_text(encoding="utf-8"))
    cells = g["cells"]
    q = np.array([c[0] for c in cells]); r = np.array([c[1] for c in cells])
    qmin, rmin = q.min() - 1, r.min() - 1
    W, H = q.max() - qmin + 2, r.max() - rmin + 2
    lut = -np.ones((W, H), dtype=np.int32)
    lut[q - qmin, r - rmin] = np.arange(len(cells))
    return g, lut, qmin, rmin


def hex_index(lut, qmin, rmin, x, y):
    q, r = axial_round(x, y)
    qi, ri = q - qmin, r - rmin
    ok = (qi >= 0) & (ri >= 0) & (qi < lut.shape[0]) & (ri < lut.shape[1])
    idx = np.full(q.shape, -1, dtype=np.int32)
    idx[ok] = lut[qi[ok], ri[ok]]
    return idx


def grid_lonlat_bounds(g):
    xs = [center(c[0], c[1])[0] for c in g["cells"]]
    ys = [center(c[0], c[1])[1] for c in g["cells"]]
    lon, lat = FROM.transform(np.array([min(xs) - 5, max(xs) + 5, min(xs) - 5, max(xs) + 5]) * 1000 + ORIGIN[0] * 1000,
                              np.array([min(ys) - 5, min(ys) - 5, max(ys) + 5, max(ys) + 5]) * 1000 + ORIGIN[1] * 1000)
    return min(lon), min(lat), max(lon), max(lat)


# ───────────────────────── 2. 고도 (AWS Terrain Tiles, terrarium) ─────────────────────────
def stage_elev():
    from PIL import Image
    g, lut, qmin, rmin = load_grid()
    n = len(g["cells"])
    s = np.zeros(n); s2 = np.zeros(n); c = np.zeros(n); mx = np.full(n, -1e9)
    lon0, lat0, lon1, lat1 = grid_lonlat_bounds(g)
    z = 10
    def tx(lon): return int((lon + 180) / 360 * 2 ** z)
    def ty(lat): return int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2 ** z)
    xs = range(tx(lon0), tx(lon1) + 1); ys = range(ty(lat1), ty(lat0) + 1)
    log("elev tiles", len(xs) * len(ys))
    pix = (np.arange(256) + 0.5) / 256
    done = 0
    for X in xs:
        lon = (X + pix) / 2 ** z * 360 - 180
        for Y in ys:
            ny = (Y + pix) / 2 ** z
            lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * ny))))
            LON, LAT = np.meshgrid(lon, lat)
            x, y = proj_km(LON.ravel(), LAT.ravel())
            idx = hex_index(lut, qmin, rmin, x, y)
            if (idx < 0).all():
                continue
            img = np.asarray(Image.open(io.BytesIO(get(f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{X}/{Y}.png"))).convert("RGB"), dtype=np.float64)
            e2 = img[..., 0] * 256 + img[..., 1] + img[..., 2] / 256 - 32768
            # 튀는 화소(타일 잡음) 제거: 3×3 중앙값과 250m 넘게 차이 나면 중앙값으로
            pd = np.pad(e2, 1, mode="edge")
            med = np.median(np.stack([pd[a:a + 256, b:b + 256] for a in range(3) for b in range(3)]), 0)
            e2 = np.where(np.abs(e2 - med) > 250, med, e2)
            e = e2.ravel()
            m = idx >= 0
            ii, ee = idx[m], np.maximum(e[m], 0)
            np.add.at(s, ii, ee); np.add.at(s2, ii, ee * ee); np.add.at(c, ii, 1); np.maximum.at(mx, ii, ee)
            done += 1
    mean = np.where(c > 0, s / np.maximum(c, 1), 0)
    sd = np.sqrt(np.maximum(s2 / np.maximum(c, 1) - mean ** 2, 0))
    log("elev tiles fetched", done, "cells w/o data", int((c == 0).sum()))
    json.dump({"mean": np.round(mean).astype(int).tolist(), "max": np.round(np.maximum(mx, 0)).astype(int).tolist(),
               "sd": np.round(sd).astype(int).tolist()}, open(B / "elev.json", "w"))


# ───────────────────────── 3. 토지피복 (ESA WorldCover 2021) ─────────────────────────
LC = {10: 0, 20: 0, 95: 0, 40: 1, 50: 2, 30: 3, 60: 3, 100: 3, 70: 3, 80: 4, 90: 4}   # 숲, 농경지, 시가지, 초지·나지, 수역·습지


def stage_landcover():
    import rasterio
    from rasterio.enums import Resampling
    g, lut, qmin, rmin = load_grid()
    n = len(g["cells"])
    cnt = np.zeros((n, 5))
    tiles = [(33, 123), (33, 126), (33, 129), (36, 123), (36, 126), (36, 129)]
    os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
    os.environ.setdefault("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif")
    lutc = np.full(256, -1); [lutc.__setitem__(k, v) for k, v in LC.items()]
    for la, lo in tiles:
        url = f"/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N{la:02d}E{lo:03d}_Map.tif"
        try:
            with rasterio.open(url) as ds:
                N = 3000   # 3° / 3000 ≈ 100 m
                a = ds.read(1, out_shape=(N, N), resampling=Resampling.nearest)
                b = ds.bounds
        except Exception as e:
            log("  landcover tile fail", la, lo, e); continue
        lon = b.left + (np.arange(N) + 0.5) * (b.right - b.left) / N
        lat = b.top - (np.arange(N) + 0.5) * (b.top - b.bottom) / N
        for k in range(0, N, 500):   # 메모리 아끼며 띠 단위로
            LON, LAT = np.meshgrid(lon, lat[k:k + 500])
            x, y = proj_km(LON.ravel(), LAT.ravel())
            idx = hex_index(lut, qmin, rmin, x, y)
            cls = lutc[a[k:k + 500].ravel()]
            m = (idx >= 0) & (cls >= 0)
            np.add.at(cnt, (idx[m], cls[m]), 1)
        log("  landcover tile", la, lo, "ok")
    tot = cnt.sum(1, keepdims=True)
    share = np.where(tot > 0, cnt / np.maximum(tot, 1), 0)
    log("landcover cells w/o data", int((tot[:, 0] == 0).sum()))
    json.dump({"share": np.round(share * 100).astype(int).tolist()}, open(B / "landcover.json", "w"))


# ───────────────────────── 4. 기후 (WorldClim 2.1, 1970–2000 평년) ─────────────────────────
def stage_climate():
    import rasterio
    g, lut, qmin, rmin = load_grid()
    xs = np.array([center(c[0], c[1])[0] for c in g["cells"]]); ys = np.array([center(c[0], c[1])[1] for c in g["cells"]])
    lon, lat = FROM.transform((xs + ORIGIN[0]) * 1000, (ys + ORIGIN[1]) * 1000)
    out = {}
    for var in ("tavg", "prec"):
        zp = B / f"wc_{var}.zip"
        if not zp.exists():
            log("download worldclim", var)
            zp.write_bytes(get(f"https://geodata.ucdavis.edu/climate/worldclim/2_1/base/wc2.1_30s_{var}.zip", timeout=1800)
                           if os.environ.get("WC_RES") == "30s" else
                           get(f"https://geodata.ucdavis.edu/climate/worldclim/2_1/base/wc2.1_2.5m_{var}.zip", timeout=900))
        zf = zipfile.ZipFile(zp)
        months = []
        for nm in sorted(zf.namelist()):
            if not nm.endswith(".tif"):
                continue
            p = B / pathlib.Path(nm).name
            if not p.exists():
                p.write_bytes(zf.read(nm))
            with rasterio.open(p) as ds:
                win = rasterio.windows.from_bounds(123.5, 32.5, 132.5, 39.5, ds.transform)
                a = ds.read(1, window=win, masked=True).astype(float).filled(np.nan)
                tr = ds.window_transform(win)
            # 헥스 중심 주변 이중선형 + 결측(바다) 시 가까운 육지 값
            col = (lon - tr.c) / tr.a - 0.5; row = (lat - tr.f) / tr.e - 0.5
            vals = np.full(len(lon), np.nan)
            for dr, dc in [(0, 0), (0, 1), (1, 0), (-1, 0), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1), (0, 2), (2, 0), (0, -2), (-2, 0)]:
                rr = np.clip(np.round(row).astype(int) + dr, 0, a.shape[0] - 1)
                cc = np.clip(np.round(col).astype(int) + dc, 0, a.shape[1] - 1)
                v = a[rr, cc]
                fill = np.isnan(vals) & ~np.isnan(v)
                vals[fill] = v[fill]
            months.append(vals)
        M = np.array(months)
        out[var] = (np.nanmean(M, 0) if var == "tavg" else np.nansum(M, 0)).tolist()
        log("climate", var, len(months), "months")
    json.dump({"temp": [None if math.isnan(v) else round(v, 1) for v in out["tavg"]],
               "prec": [None if (math.isnan(v) or v == 0) else round(v) for v in out["prec"]]}, open(B / "climate.json", "w"))


# ───────────────────────── 5. 인구 분포 (WorldPop 2025 1 km R2025A, 시군구 주민등록인구로 보정) ─────────────────────────
def stage_pop():
    import rasterio
    g, lut, qmin, rmin = load_grid()
    n = len(g["cells"])
    p = B / "kor_pop.tif"
    # 최신 WorldPop R2025A(2015–2030 연도별 추정)를 먼저 시도, 실패 시 2020 UNadj로 폴백
    yp = B / "kor_pop.year"
    src_year = int(yp.read_text()) if p.exists() and yp.exists() else None
    if not p.exists():
        for year, url in [
                (2025, "https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2025/KOR/v1/1km_ua/constrained/kor_pop_2025_CN_1km_R2025A_UA_v1.tif"),
                (2020, "https://data.worldpop.org/GIS/Population/Global_2000_2020_1km_UNadj/2020/KOR/kor_ppp_2020_1km_Aggregated_UNadj.tif"),
                (2020, "https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2020/KOR/kor_ppp_2020_1km_Aggregated.tif")]:
            try:
                p.write_bytes(get(url, timeout=600)); src_year = year; yp.write_text(str(year)); break
            except Exception as e:
                log("  worldpop fail", year, e)
    if src_year is None:
        src_year = 2020
    s = np.zeros(n)
    with rasterio.open(p) as ds:
        a = ds.read(1, masked=True).astype(float).filled(0)
        a[a < 0] = 0
        b = ds.bounds; H, W = a.shape
        # 1 km 화소를 4×4로 쪼개 헥스 경계 오차를 줄임
        k = 4
        lon = b.left + (np.arange(W * k) + 0.5) * (b.right - b.left) / (W * k)
        lat = b.top - (np.arange(H * k) + 0.5) * (b.top - b.bottom) / (H * k)
        for i0 in range(0, H * k, 400):
            LON, LAT = np.meshgrid(lon, lat[i0:i0 + 400])
            v = np.repeat(np.repeat(a[i0 // k:(i0 + 400) // k + 1], k, 0), k, 1)[: LAT.shape[0] % (400 + 1) or 400, : W * k]
            v = v[:LAT.shape[0]] / (k * k)
            x, y = proj_km(LON.ravel(), LAT.ravel())
            idx = hex_index(lut, qmin, rmin, x, y)
            m = idx >= 0
            np.add.at(s, idx[m], v.ravel()[m])
    log("worldpop sum", round(s.sum()))
    json.dump({"pop": np.round(s).astype(int).tolist(), "year": src_year}, open(B / "pop.json", "w"))


# ───────────────────────── 6. 하천 (OpenStreetMap, Overpass) ─────────────────────────
RIVERS = ["한강", "북한강", "남한강", "임진강", "한탄강", "소양강", "홍천강", "섬강", "평창강", "동강", "서강", "달천", "경안천",
          "안성천", "삽교천", "금강", "미호강", "갑천", "만경강", "동진강", "영산강", "황룡강", "지석강", "섬진강", "보성강",
          "탐진강", "낙동강", "남강", "황강", "금호강", "내성천", "위천", "밀양강", "형산강", "태화강", "오십천", "남대천", "경호강"]


def stage_rivers():
    import shapely.geometry as sg
    q = f"""[out:json][timeout:300];
area["ISO3166-1"="KR"][admin_level=2]->.k;
way["waterway"="river"]["name"~"^({'|'.join(RIVERS)})$"](area.k);
out geom;"""
    data = None
    for ep in ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
               "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]:
        try:
            data = json.loads(get(ep + "?data=" + urllib.parse.quote(q), timeout=400, tries=2)); break
        except Exception as e:
            log("  overpass fail", ep, e)
    if not data:
        raise RuntimeError("overpass")
    lines = {}
    for el in data["elements"]:
        if "geometry" not in el:
            continue
        nm = el["tags"].get("name")
        pts = np.array([[p["lon"], p["lat"]] for p in el["geometry"]])
        x, y = proj_km(pts[:, 0], pts[:, 1])
        lines.setdefault(nm, []).append(sg.LineString(np.column_stack([x, y])))
    out = []
    for nm, ls in lines.items():
        merged = shapely.line_merge(unary_union(ls)).simplify(0.25)
        for part in getattr(merged, "geoms", [merged]):
            if part.length < 3:
                continue
            out.append({"n": nm, "c": [[round(a, 1), round(b, 1)] for a, b in part.coords]})
    log("rivers", len(lines), "names,", len(out), "lines")
    json.dump(out, open(B / "rivers.json", "w"), ensure_ascii=False)


# ───────────────────────── 7. 통계 (클사무관의 라이프 인덱스 데이터 재사용) ─────────────────────────
def stage_stats():
    local = ROOT.parent / "data" / "data.json"   # 같은 레포(라이프 인덱스) 데이터
    raw = local.read_bytes() if local.exists() else get("https://raw.githubusercontent.com/lloydknam/life-stats/main/data/data.json")
    (B / "lifestats.json").write_bytes(raw)
    log("life-stats data", len(raw) // 1024, "KB")


# ───────────────────────── 8. 합치기 ─────────────────────────
def opt(name):
    p = B / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def stage_assemble():
    g, lut, qmin, rmin = load_grid()
    keys = g["keys"]
    cells = g["cells"]
    n = len(cells)
    if not (B / "lifestats.json").exists():
        stage_stats()   # 통계는 같은 레포 파일이라 늘 새로 읽음
    elev, lc, cl, pop, rivers, ls = (opt(x) for x in ("elev.json", "landcover.json", "climate.json", "pop.json", "rivers.json", "lifestats.json"))
    region_pop = (ls or {}).get("population", {}).get("sigungu", {})
    # WorldPop 분포를 시군구 주민등록인구로 맞춤
    hp = np.array(pop["pop"], dtype=float) if pop else np.ones(n)
    ridx = np.array([c[2] for c in cells])
    scaled = np.zeros(n)
    for p, k in enumerate(keys):
        m = ridx == p
        tot = hp[m].sum()
        target = region_pop.get(k)
        if target and m.any():
            scaled[m] = hp[m] / tot * target if tot > 0 else target / m.sum()
    # 인구 가중 중심(라벨 위치)
    xs = np.array([center(c[0], c[1])[0] for c in cells]); ys = np.array([center(c[0], c[1])[1] for c in cells])
    lab = {}
    for p, k in enumerate(keys):
        m = ridx == p
        w = scaled[m] ** 1.5 + 1e-9
        if m.any():
            cx, cy = (xs[m] * w).sum() / w.sum(), (ys[m] * w).sum() / w.sum()
            # 가장 가까운 자기 헥스로 붙임(바다 위에 뜨지 않게)
            j = np.argmin((xs[m] - cx) ** 2 + (ys[m] - cy) ** 2)
            lab[k] = [round(float(xs[m][j]), 2), round(float(ys[m][j]), 2)]
        else:
            lab[k] = g["rep"][k]
    sido_lab = {}
    for s in METRO + ["경기", "강원", "충북", "충남", "전북", "경북", "경남", "제주"]:
        m = np.array([keys[p].startswith(s + "|") for p in ridx])
        if m.any():
            w = scaled[m] ** 1.5 + 1e-9
            cx, cy = (xs[m] * w).sum() / w.sum(), (ys[m] * w).sum() / w.sum()
            j = np.argmin((xs[m] - cx) ** 2 + (ys[m] - cy) ** 2)
            sido_lab[s] = [round(float(xs[m][j]), 2), round(float(ys[m][j]), 2)]
    out = {
        "meta": {"built": time.strftime("%Y-%m-%d"), "hexWidthKm": W_KM, "hexAreaKm2": round(HEX_AREA, 2), "R": R_KM,
                 "origin": ORIGIN, "crs": "EPSG:5179", "n": n, "popYear": (pop or {}).get("year"),
                 "has": {"elev": bool(elev), "landcover": bool(lc), "climate": bool(cl), "pop": bool(pop), "rivers": bool(rivers)}},
        "keys": keys,
        "q": [c[0] for c in cells], "r": [c[1] for c in cells], "reg": [c[2] for c in cells],
        "fog": g["fog"],
        "elev": elev, "lc": lc["share"] if lc else None, "temp": cl["temp"] if cl else None, "prec": cl["prec"] if cl else None,
        "pop": np.round(scaled).astype(int).tolist(),
        "label": lab, "sidoLabel": sido_lab, "areas": g["areas"],
        "rivers": rivers or [],
        "poi": [[t, nm, *[round(float(v), 2) for v in proj_km(lo, la)], h] for t, nm, la, lo, h in POI],
    }
    if ls:
        out["stats"] = {"themes": ls["themes"], "values": ls["values"], "sidoValues": ls["sidoValues"],
                        "population": ls["population"], "series": ls.get("series", {}), "updated": ls["meta"].get("updated")}
    p = ROOT / "data" / "map.json"
    p.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log("map.json", p.stat().st_size // 1024, "KB", "hexes", n)


# ───────────────────────── 4. 실제 경계 벡터 ─────────────────────────
SIDO_MERGE = {"광주": "전남광주", "전남": "전남광주"}


def ring_ints(coords):
    a = np.asarray(coords, dtype=float)
    return np.round(a[:-1] * 10).astype(int).ravel().tolist()   # 0.1 km 단위 정수


def geom_rings(g):
    out = []
    for part in getattr(g, "geoms", [g]):
        if part.is_empty or part.geom_type != "Polygon":
            continue
        out.append(ring_ints(part.exterior.coords))
        for h in part.interiors:
            out.append(ring_ints(h.coords))
    return out


def drop_slivers(g, min_area=0.5):
    """시군구 경계 병합 때 생기는 미세한 틈(구멍)을 제거. min_area(km²) 미만 구멍만 메운다."""
    from shapely.geometry import Polygon, MultiPolygon
    parts = getattr(g, "geoms", [g])
    out = []
    for part in parts:
        if part.geom_type != "Polygon":
            continue
        holes = [h for h in part.interiors if Polygon(h).area >= min_area]
        out.append(Polygon(part.exterior, holes))
    return shapely.make_valid(MultiPolygon(out)) if out else g


def clean(g, tol):
    """자기교차·얇은 가시 제거 후 위상 보존 단순화. 가시(spike)는 음·양 버퍼로 잘라낸다."""
    g = shapely.make_valid(g)
    if tol > 0:
        g = g.simplify(tol, preserve_topology=True)
    g = g.buffer(0.02, join_style=2).buffer(-0.02, join_style=2)
    g = shapely.make_valid(g)
    return g


def stage_vectors():
    groups = load_groups()
    keys = list(groups)
    TOL = float(os.environ.get("VEC_TOL", "0.12"))
    # 원본 해상도로 먼저 합친 뒤 한 번만 단순화 → 조각 사이 틈(가시) 방지
    full = {k: drop_slivers(to_km_geom(unary_union(groups[k]).buffer(0))) for k in keys}
    regions = {k: geom_rings(clean(full[k], TOL)) for k in keys}
    sido_parts = {}
    for k in keys:
        s = SIDO_MERGE.get(k.split("|")[0], k.split("|")[0])
        sido_parts.setdefault(s, []).append(full[k])
    sido = {s: geom_rings(clean(unary_union(v), TOL)) for s, v in sido_parts.items()}
    land = clean(drop_slivers(unary_union(list(full.values()))), TOL)
    minx, miny, maxx, maxy = land.bounds
    nb = json.loads((ROOT / "scripts" / "ref" / "neighbors.json").read_text())
    from shapely.geometry import box
    clip = box(minx - 80, miny - 80, maxx + 80, maxy + 80)
    foreign = unary_union([to_km_geom(shape(f["geometry"]).buffer(0)) for f in nb["features"] if f["properties"]["a3"] != "KOR"])
    foreign = clean(foreign.intersection(clip), TOL * 2)
    out = {"meta": {"tol_km": TOL, "unit": "0.1km", "source": "southkorea-maps 2018 시군구, 4326→EPSG:5179"},
           "regions": regions, "sido": sido, "land": geom_rings(land), "foreign": geom_rings(foreign)}
    p = ROOT / "data" / "boundaries.json"
    p.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log("boundaries.json", p.stat().st_size // 1024, "KB", "regions", len(regions))


STAGES = {"grid": stage_grid, "elev": stage_elev, "landcover": stage_landcover, "climate": stage_climate,
          "pop": stage_pop, "rivers": stage_rivers, "stats": stage_stats, "assemble": stage_assemble, "vectors": stage_vectors}

if __name__ == "__main__":
    args = sys.argv[1:] or ["all"]
    if args == ["all"]:
        args = list(STAGES)
    report = []
    for a in args:
        t = time.time()
        try:
            STAGES[a](); report.append(f"{a}: ok ({time.time() - t:.0f}s)")
        except Exception as e:
            import traceback; traceback.print_exc()
            report.append(f"{a}: FAIL {e}")
            if a in ("grid", "assemble"):
                print("\n".join(report)); sys.exit(1)
    print("\n".join(report))
    (ROOT / "data" / "build_report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
