/* 클사무관의 행정지도 — 대한민국 헥스 지도 */
(() => {
"use strict";
const $ = id => document.getElementById(id);
const S3 = Math.sqrt(3);
const DIRS = [[0, 1], [-1, 1], [-1, 0], [0, -1], [1, -1], [1, 0]];   // 변 e(꼭짓점 e~e+1) 건너편 이웃
const SIDO_FULL = {서울: "서울특별시", 부산: "부산광역시", 대구: "대구광역시", 인천: "인천광역시", 광주: "광주광역시", 대전: "대전광역시",
  울산: "울산광역시", 세종: "세종특별자치시", 전남광주: "전남광주통합특별시", 경기: "경기도", 강원: "강원특별자치도", 충북: "충청북도", 충남: "충청남도",
  전북: "전북특별자치도", 경북: "경상북도", 경남: "경상남도", 제주: "제주특별자치도"};
const METRO = new Set(["서울", "부산", "대구", "인천", "대전", "울산", "세종"]);
// 2026.7.1 광주광역시+전라남도 → 전남광주통합특별시. 통계 키는 옛 '광주|구', '전남|시군' 그대로 두고 화면에서만 묶는다.
const MERGE = {광주: "전남광주", 전남: "전남광주"};
const UNI = "전남광주";
const SIDO_COL = {서울: "#ef5350", 부산: "#42a5f5", 대구: "#ab47bc", 인천: "#26c6da", 광주: "#ffa726", 대전: "#ec407a", 울산: "#66bb6a",
  세종: "#ffca28", 경기: "#5c6bc0", 강원: "#29b6f6", 충북: "#ff7043", 충남: "#9ccc65", 전북: "#e53935", 전남광주: "#ffa726",
  경북: "#7e57c2", 경남: "#26a69a", 제주: "#d4e157"};
const LC_NAMES = ["숲", "농경지", "시가지", "초지·나지", "수역"];
const LC_COLS = ["#3e7a3f", "#e0c35a", "#d9584f", "#9aa58a", "#3d82b5"];

let D, N, R, cx, cy, reg, keyIdx, regHex, regSido, regName, terrain, shade;
let coastSeg, sggSeg, sidoSeg, ring1 = [], ring2 = [], fogC = [];
let labels = [], riverLab = [];
let showLabels = true;
let mode = "vec", VEC = null, regPath = [], regBox = [], sidoPath = {}, sidoBox = {}, landPath = null, foreignPath = null;
const isVec = () => mode === "vec" && !!VEC;
const hctx = document.createElement("canvas").getContext("2d");
let W = 0, H = 0, DPR = 1;
const view = {x: 0, y: 0, k: 1};
let layer = "terrain", sel = null, selHex = -1, selSeg = null;
let PLAY = null;          // 재생 중인 시계열: {id, i(시점 인덱스), n, timer, raf, hold}
let TWEEN = null;         // 재생 중 시점 사이 보간 상태: {id, a, b, e} (e: 0~1 이징 값)
const TWEEN_MS = 412, HOLD_MS = 176;   // 한 칸 색 전환 시간, 칸 사이 멈춤 (재생 속도 1.7배)
const RANGE = {};         // 지표별 전 시점 값(색 범위를 시점과 무관하게 고정)
const cv = $("map"), ctx = cv.getContext("2d");

/* ── 유틸 ── */
const fmtInt = v => Math.round(v).toLocaleString("ko-KR");
function man(p) {           // 927만, 9천
  if (p >= 1e4) { const m = p / 1e4; return (m >= 100 ? Math.round(m) : m >= 10 ? Math.round(m) : Math.round(m * 10) / 10) + "만"; }
  return Math.round(p / 1e3) + "천";
}
function shortName(n) { return n.length > 2 && /[시군]$/.test(n) ? n.slice(0, -1) : n; }
function hash(i) { let x = (i + 1) * 2654435761 >>> 0; x ^= x >>> 15; x = Math.imul(x, 2246822519) >>> 0; x ^= x >>> 13; return (x >>> 0) / 4294967296; }
function hex2rgb(h) { const n = parseInt(h.slice(1), 16); return [n >> 16 & 255, n >> 8 & 255, n & 255]; }
function rgb(a) { return `rgb(${a[0] | 0},${a[1] | 0},${a[2] | 0})`; }
function mix(a, b, t) { return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t]; }
function ramp(stops, t) {   // stops: [[t, "#hex"], ...]
  t = Math.max(0, Math.min(1, t));
  for (let i = 1; i < stops.length; i++) if (t <= stops[i][0]) {
    const a = stops[i - 1], b = stops[i]; return mix(hex2rgb(a[1]), hex2rgb(b[1]), (t - a[0]) / (b[0] - a[0] || 1));
  }
  return hex2rgb(stops[stops.length - 1][1]);
}
function gradCSS(stops) { return `linear-gradient(90deg,${stops.map(s => `${s[1]} ${s[0] * 100}%`).join(",")})`; }
function quant(arr, p) { const a = arr.filter(v => v != null && isFinite(v)).sort((x, y) => x - y); if (!a.length) return 0; return a[Math.min(a.length - 1, Math.max(0, Math.round(p * (a.length - 1))))]; }
const hkey = (q, r) => (q + 4096) * 8192 + (r + 4096);
function toast(t) { const e = $("toast"); e.textContent = t; e.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => e.hidden = true, 2200); }

/* ── 좌표 ── */
const sx = x => (x - view.x) * view.k + W / 2;
const sy = y => -(y - view.y) * view.k + H / 2;
const wx = X => (X - W / 2) / view.k + view.x;
const wy = Y => -(Y - H / 2) / view.k + view.y;
function axial(x, y) {
  const q = (S3 / 3 * x - y / 3) / R, r = (2 / 3 * y) / R, s = -q - r;
  let rq = Math.round(q), rr = Math.round(r); const rs = Math.round(s);
  const dq = Math.abs(rq - q), dr = Math.abs(rr - r), ds = Math.abs(rs - s);
  if (dq > dr && dq > ds) rq = -rr - rs; else if (dr > ds) rr = -rq - rs;
  return [rq, rr];
}
const ctr = (q, r) => [R * S3 * (q + r / 2), R * 1.5 * r];
const CORN = [...Array(6)].map((_, i) => [Math.cos((60 * i + 30) * Math.PI / 180), Math.sin((60 * i + 30) * Math.PI / 180)]);

/* ── 데이터 준비 ── */
async function load() {
  const [dj, vj, fj] = await Promise.all([fetch("data/map.json", {cache: "no-cache"}).then(r => r.json()),
    fetch("data/boundaries.json", {cache: "no-cache"}).then(r => r.ok ? r.json() : null).catch(() => null),
    // 예보 값은 별도 파일(일일 갱신)을 직접 읽는다. map.json 동기화 작업과 충돌하지 않도록 분리.
    fetch("../data/forecast_temp.json", {cache: "no-cache"}).then(r => r.ok ? r.json() : null).catch(() => null)]);
  D = dj;
  if (fj) {
    D.stats = D.stats || {}; D.stats.values = D.stats.values || {};
    for (const [k, id] of [["values", "fcst_temp"], ["fcst_prec", "fcst_prec"], ["fcst_cloud", "fcst_cloud"], ["fcst_rainp", "fcst_rainp"], ["fcst_wind", "fcst_wind"], ["fcst_uv", "fcst_uv"], ["fcst_pm25", "fcst_pm25"]])
      if (fj[k]) D.stats.values[id] = fj[k];
    D.fcstUpdated = fj.updated || null;
  }
  N = D.q.length; R = D.meta.R;
  cx = new Float64Array(N); cy = new Float64Array(N); reg = Int32Array.from(D.reg);
  keyIdx = new Map();
  for (let i = 0; i < N; i++) { const c = ctr(D.q[i], D.r[i]); cx[i] = c[0]; cy[i] = c[1]; keyIdx.set(hkey(D.q[i], D.r[i]), i); }
  regSido = D.keys.map(k => { const s0 = k.split("|")[0]; return MERGE[s0] || s0; }); regName = D.keys.map(k => k.split("|")[1]);
  regHex = D.keys.map(() => []);
  for (let i = 0; i < N; i++) regHex[reg[i]].push(i);
  // 안개·얕은 바다
  const fogSet = new Set(D.fog.map(f => hkey(f[0], f[1])));
  fogC = D.fog.map(f => ctr(f[0], f[1]));
  const r1 = new Set();
  for (let i = 0; i < N; i++) for (const [dq, dr] of DIRS) {
    const q = D.q[i] + dq, r = D.r[i] + dr, k = hkey(q, r);
    if (!keyIdx.has(k) && !fogSet.has(k) && !r1.has(k)) { r1.add(k); ring1.push(ctr(q, r)); }
  }
  const r2 = new Set();
  for (const k of r1) {
    const q = Math.floor(k / 8192) - 4096, r = k % 8192 - 4096;
    for (const [dq, dr] of DIRS) {
      const kk = hkey(q + dq, r + dr);
      if (!keyIdx.has(kk) && !fogSet.has(kk) && !r1.has(kk) && !r2.has(kk)) { r2.add(kk); ring2.push(ctr(q + dq, r + dr)); }
    }
  }
  // 경계선
  const co = [], sg = [], sd = [];
  for (let i = 0; i < N; i++) for (let e = 0; e < 6; e++) {
    const j = keyIdx.get(hkey(D.q[i] + DIRS[e][0], D.r[i] + DIRS[e][1]));
    const a = CORN[e], b = CORN[(e + 1) % 6];
    const seg = [cx[i] + R * a[0], cy[i] + R * a[1], cx[i] + R * b[0], cy[i] + R * b[1]];
    if (j === undefined) co.push(...seg);
    else if (j > i && reg[j] !== reg[i]) (regSido[reg[j]] !== regSido[reg[i]] ? sd : sg).push(...seg);
  }
  coastSeg = Float32Array.from(co); sggSeg = Float32Array.from(sg); sidoSeg = Float32Array.from(sd);
  // 기후 격자가 닿지 않는 작은 섬(독도 등): 같은 시군구 다른 칸 평균으로 채운다
  for (const f of ["temp", "prec"]) {
    const A = D[f]; if (!A) continue;
    for (let i = 0; i < N; i++) if (A[i] == null) {
      const o = regHex[reg[i]].map(j => A[j]).filter(v => v != null);
      if (o.length) A[i] = o.reduce((a, b) => a + b, 0) / o.length;
    }
  }
  classifyTerrain();
  buildLabels();
  buildRiverLabels();
  buildVectors(vj);
}

/* ── 지형 분류 ── */
const T = {SEA: 0, FARM: 1, FOREST: 2, HILLS: 3, FHILLS: 4, MOUNT: 5, SNOW: 6, URBAN: 7, TOWN: 8, GRASS: 9, LAKE: 10, PLAIN: 11};
const T_COL = {1: "#d8c06a", 2: "#3f7b40", 3: "#8a9a58", 4: "#56803f", 5: "#86755f", 6: "#b9b3a6", 7: "#cfa79c", 8: "#c7b78a", 9: "#93b467", 10: "#3f86b8", 11: "#b9c27a"};
const T_NAME = {1: "농경지", 2: "숲", 3: "구릉", 4: "숲 덮인 구릉", 5: "산악", 6: "고산", 7: "시가지", 8: "읍·근교", 9: "초지", 10: "호수·하천", 11: "평지"};
function classifyTerrain() {
  terrain = new Uint8Array(N); shade = new Uint8Array(N);
  const E = D.elev, L = D.lc;
  for (let i = 0; i < N; i++) {
    shade[i] = Math.floor(hash(i) * 3);
    if (!E || !L) { terrain[i] = T.PLAIN; continue; }
    const [fo, cr, ur, gr, wa] = L[i], m = E.mean[i], mx = E.max[i], sd = E.sd[i];
    let t;
    if (wa >= 55) t = T.LAKE;
    else if (ur >= 42) t = T.URBAN;
    else if (mx >= 1500 || m >= 1000) t = T.SNOW;
    else if (m >= 560 || mx >= 1150) t = T.MOUNT;
    else if (m >= 230 || sd >= 85) t = fo >= 50 ? T.FHILLS : T.HILLS;
    else if (ur >= 22) t = T.TOWN;
    else if (fo >= 55) t = T.FOREST;
    else if (cr >= 35) t = T.FARM;
    else if (fo >= 35) t = T.FOREST;
    else if (gr >= 30) t = T.GRASS;
    else t = cr >= fo ? T.FARM : T.FOREST;
    terrain[i] = t;
  }
}

/* ── 레이어 정의 ── */
const P_GOOD = [[0, "#b4381f"], [.25, "#ec8a2f"], [.5, "#f3dc8a"], [.75, "#8cc46c"], [1, "#1f7a43"]];
const P_DIV = [[0, "#2166ac"], [.3, "#67a9cf"], [.5, "#efe6cf"], [.7, "#ef8a62"], [1, "#b2182b"]];
const P_SEQ = [[0, "#2b1d5c"], [.35, "#7b3294"], [.65, "#e0607e"], [1, "#fbd38d"]];
const P_DEN = [[0, "#163a2f"], [.25, "#3a7a4a"], [.5, "#c9b458"], [.75, "#e7783f"], [1, "#ffe4e1"]];
const P_ELEV = [[0, "#3f7d3a"], [.08, "#7fa653"], [.2, "#c9c27a"], [.4, "#c89a5a"], [.65, "#8d5f3e"], [.85, "#7b6f69"], [1, "#f1f1ef"]];
const P_TEMP = [[0, "#3b5bbd"], [.3, "#7fb2d8"], [.55, "#f2e3a0"], [.8, "#f08a4b"], [1, "#c0392b"]];
// 예보 기온: 범위 -10°C ~ +40°C. 0°C 초록, 15°C 노랑, 30°C 붉은색
const P_FPREC = [[0, "#ffffff"], [.33, "#9fd0c8"], [.66, "#3f8fc0"], [1, "#0b1f5c"]];   // 예보 강수량: 0~30mm
const P_FCLOUD = [[0, "#f4f6f8"], [1, "#2b3440"]];   // 예보 구름량: 0~100%
const P_FRAINP = [[0, "#ffffff"], [.5, "#7fb2d8"], [1, "#0b1f5c"]];   // 강수확률 0~100%
const P_FWIND = [[0, "#eef7ee"], [.5, "#7cc08a"], [1, "#1d6b3a"]];   // 풍속 0~10 m/s
const P_FUV = [[0, "#fff7d6"], [.4, "#f2b33d"], [.7, "#e05c2a"], [1, "#7a1f8a"]];   // 자외선 0~11
const P_FPM = [[0, "#ffffff"], [.5, "#e8604c"], [1, "#7a1409"]];   // PM2.5 0 흰색 → 100 붉은색 계열   // PM2.5 0~100 (좋음·보통·나쁨)
const P_FCST = [[0, "#eef6ff"], [.2, "#2e9e5b"], [.5, "#f2e3a0"], [.8, "#c0392b"], [1, "#7a1409"]];
const P_PREC = [[0, "#f1e7c4"], [.35, "#9fd0c8"], [.7, "#3f8fc0"], [1, "#1c3f8f"]];

function statLayer(id, name) {
  const ind = findInd(id);
  return {id, name: name || ind?.name, kind: "stat", ind};
}
const TABS = [
  {id: "terrain", name: "지형"}, {id: "density", name: "인구밀도"}, {id: "elev", name: "고도"}, {id: "lc", name: "토지피복"},
  {id: "temp", name: "기온"}, {id: "prec", name: "강수량"}, {id: "fcst_temp", name: "예보 기온"}, {id: "fcst_prec", name: "예보 강수량"}, {id: "fcst_cloud", name: "예보 구름량"}, {id: "fcst_rainp", name: "예보 강수확률"}, {id: "fcst_wind", name: "예보 풍속"}, {id: "fcst_uv", name: "예보 자외선지수"}, {id: "fcst_pm25", name: "예보 미세먼지"}, {id: "popchg", name: "인구 증감"}, {id: "aging", name: "고령화"},
  {id: "birth", name: "출산율"}, {id: "fiscal_indep", name: "재정자립도"}, {id: "employment", name: "고용률"}, {id: "wage", name: "평균 급여"},
];
function findInd(id) {
  if (!D.stats) return null;
  if (id === "fcst_temp") return {id, name: "예보 기온", unit: "°C", higherIsBetter: true, yearSigungu: null,
    source: "Open-Meteo (CC BY 4.0, 시군구 대표지점)", note: "시간별 2m 기온 예보의 오늘 평균. 갱신 시점에 따라 달라짐"};
  if (id === "fcst_prec") return {id, name: "예보 강수량", unit: "mm", higherIsBetter: true, yearSigungu: null,
    source: "Open-Meteo (CC BY 4.0, 시군구 대표지점)", note: "시간별 강수량 예보의 오늘 합계"};
  if (id === "fcst_cloud") return {id, name: "예보 구름량", unit: "%", higherIsBetter: false, yearSigungu: null,
    source: "Open-Meteo (CC BY 4.0, 시군구 대표지점)", note: "시간별 구름량 예보의 오늘 평균"};
  if (id === "fcst_rainp") return {id, name: "예보 강수확률", unit: "%", higherIsBetter: false, yearSigungu: null,
    source: "Open-Meteo (CC BY 4.0, 시군구 대표지점)", note: "시간별 강수확률 예보의 오늘 평균"};
  if (id === "fcst_wind") return {id, name: "예보 풍속", unit: "m/s", higherIsBetter: false, yearSigungu: null,
    source: "Open-Meteo (CC BY 4.0, 시군구 대표지점)", note: "10m 높이 시간별 풍속 예보의 오늘 평균"};
  if (id === "fcst_uv") return {id, name: "예보 자외선지수", unit: "UV", higherIsBetter: false, yearSigungu: null,
    source: "Open-Meteo (CC BY 4.0, 시군구 대표지점)", note: "시간별 자외선 지수의 오늘 최댓값"};
  if (id === "fcst_pm25") return {id, name: "예보 미세먼지(PM2.5)", unit: "㎍/㎥", higherIsBetter: false, yearSigungu: null,
    source: "Open-Meteo 대기질 (CC BY 4.0, 시군구 대표지점)", note: "시간별 PM2.5 예보의 오늘 평균"};
  if (id === "popchg") return {id, name: "인구 증감률(자연증가+순이동)", unit: "‰", higherIsBetter: true, yearSigungu: "2025",
    source: "국가데이터처 인구동향조사·국내인구이동통계", note: "천 명당 (출생−사망) + (전입−전출)"};
  for (const t of D.stats.themes) for (const i of t.indicators) if (i.id === id) return {...i, theme: t.name};
  return null;
}
function sidoPop(s) {
  const P = D.stats?.population?.sido || {};
  return s === UNI ? (P[UNI] ?? ((P.광주 || 0) + (P.전남 || 0))) : P[s];
}
function statValue(id, key) {
  const V = D.stats?.values; if (!V) return null;
  if (PLAY && PLAY.id === id) return seriesAt(id, key, PLAY.i);
  if (id === "popchg") { const a = V.natural_inc?.[key], b = V.net_migration?.[key]; return a != null && b != null ? a + b : null; }
  const v = V[id]?.[key]; return v == null ? null : v;
}
function sidoStat(id, s) {
  const V = D.stats?.sidoValues; if (!V) return null;
  if (s === UNI) {
    if (id !== "popchg" && V[id]?.[UNI] != null) return V[id][UNI];
    // 통합 이전 표: 광주·전남 값을 인구로 가중평균(근사)
    const P = D.stats.population?.sido || {}, a = sidoStat(id, "광주"), b = sidoStat(id, "전남");
    if (a == null || b == null) return null;
    const v = (a * (P.광주 || 1) + b * (P.전남 || 1)) / ((P.광주 || 1) + (P.전남 || 1));
    return Object.assign(new Number(v), {approx: true});
  }
  if (id === "popchg") { const a = V.natural_inc?.[s], b = V.net_migration?.[s]; return a != null && b != null ? a + b : null; }
  return V[id]?.[s] ?? null;
}

let colorCache = {};
function fmtPer(p) { p = String(p); return p.length === 6 ? `${p.slice(0, 4)}.${p.slice(4)}` : p; }
// 시계열 한 시점 값: 시군구 시계열이 있으면 그것을, 없으면 시도 시계열(sd)을 해당 시도에 적용한다
function seriesAt(id, key, i) {
  const S = D.stats?.series?.[id]; if (!S) return null;
  const a = S.sg?.[key]; if (a) return a[i] ?? null;
  const s0 = key.split("|")[0];
  const b = S.sd?.[s0] ?? S.sd?.[MERGE[s0]]; return b ? (b[i] ?? null) : null;
}
function seriesAll(id) {   // 색 범위는 전 시점 값으로 잡아 재생 중에도 기준이 흔들리지 않게 한다
  if (RANGE[id]) return RANGE[id];
  const s = D.stats?.series?.[id]; if (!s) return null;
  const out = []; for (const a of Object.values(s.sg)) for (const v of a) if (v != null) out.push(v);
  return RANGE[id] = out;
}
function tweenVals(id) {   // 두 시점 사이 값을 e 비율로 섞는다 (한쪽이 비면 다른 쪽 값을 쓴다)
  return D.keys.map(k => {
    const va = seriesAt(id, k, TWEEN.a), vb = seriesAt(id, k, TWEEN.b);
    if (va == null && vb == null) return null;
    const x = +(va ?? vb), y = +(vb ?? va);
    return x + (y - x) * TWEEN.e;
  });
}
function layerColors(id) {
  const ck = id + (PLAY && PLAY.id === id ? "@" + PLAY.i : "");
  if (!TWEEN && colorCache[ck]) return colorCache[ck];
  const col = new Array(N); let leg, regCol = null;
  const A = D.meta.hexAreaKm2;
  if (id === "terrain") {
    for (let i = 0; i < N; i++) { const base = hex2rgb(T_COL[terrain[i]]); const d = (shade[i] - 1) * .05; col[i] = rgb(d > 0 ? mix(base, [255, 255, 255], d) : mix(base, [0, 0, 0], -d)); }
    const used = [...new Set(terrain)].filter(t => t).sort((a, b) => a - b);
    leg = {title: "지형", sub: "고도·토지피복으로 분류", sw: used.map(t => [T_COL[t], T_NAME[t]])};
  } else if (id === "density") {
    const lo = 1, hi = 4.4;   // log10 명/km²: 10 ~ 25,000
    for (let i = 0; i < N; i++) { const d = D.pop[i] / A; col[i] = rgb(ramp(P_DEN, (Math.log10(Math.max(d, 1)) - lo) / (hi - lo))); }
    leg = {title: "인구밀도", sub: "명/km² · 추정", grad: P_DEN, ticks: ["10", "300", "5천", "2.5만"]};
  } else if (id === "elev") {
    if (!D.elev) return null;
    for (let i = 0; i < N; i++) col[i] = rgb(ramp(P_ELEV, Math.sqrt(D.elev.mean[i] / 1500)));
    leg = {title: "고도", sub: "헥스 평균, m", grad: P_ELEV, ticks: ["0", "100", "400", "900", "1,500"]};
  } else if (id === "lc") {
    if (!D.lc) return null;
    const C = LC_COLS.map(hex2rgb);
    for (let i = 0; i < N; i++) { const s = D.lc[i], t = s.reduce((a, b) => a + b, 0) || 1; let c = [0, 0, 0]; s.forEach((v, j) => { c = [c[0] + C[j][0] * v / t, c[1] + C[j][1] * v / t, c[2] + C[j][2] * v / t]; }); col[i] = rgb(c); }
    leg = {title: "토지피복", sub: "ESA WorldCover 2021, 칸 안 비율로 혼합", sw: LC_NAMES.map((n, j) => [LC_COLS[j], n])};
  } else if (id === "temp") {
    if (!D.temp) return null;
    for (let i = 0; i < N; i++) col[i] = D.temp[i] == null ? "#555" : rgb(ramp(P_TEMP, (D.temp[i] - 6) / 11));
    leg = {title: "연평균 기온", sub: "1970–2000 평년, °C", grad: P_TEMP, ticks: ["6", "9", "12", "14", "17"]};
  } else if (id === "prec") {
    if (!D.prec) return null;
    for (let i = 0; i < N; i++) col[i] = D.prec[i] == null ? "#555" : rgb(ramp(P_PREC, (D.prec[i] - 950) / 1050));
    leg = {title: "연강수량", sub: "1970–2000 평년, mm", grad: P_PREC, ticks: ["950", "1,300", "1,650", "2,000"]};
  } else {
    const ind = findInd(id); if (!ind) return null;
    let vals = TWEEN && TWEEN.id === id ? tweenVals(id) : D.keys.map(k => statValue(id, k)), sidoOnly = false;
    // 시군구 값이 없고 시도 값만 공표되는 지표: 시군구를 소속 시도 값으로 칠한다
    if (!vals.some(v => v != null && Number.isFinite(+v))) {
      const sv = D.keys.map((k, r) => sidoStat(id, regSido[r]));
      if (sv.filter(v => v != null).length >= 10) { vals = sv.map(v => v == null ? null : +v); sidoOnly = true; }
    }
    if (!vals.some(v => v != null && Number.isFinite(+v))) {
      col.fill("#46505e");
      const groups = new Map([["#46505e", Array.from({length:N}, (_, i) => i)]]);
      leg = {title: ind.name, sub: "자료 연계 대기 · " + (ind.source || "공식 통계"), na: true};
      return colorCache[id] = {id, col, groups: [...groups], leg, regCol: null};
    }
    const div = ["popchg", "natural_inc", "net_migration"].includes(id);
    const rv = (!div && seriesAll(id)) || vals;
    let lo = quant(rv, .04), hi = quant(rv, .96);
    if (div) { const m = Math.max(Math.abs(lo), Math.abs(hi)); lo = -m; hi = m; }
    const FX = {fcst_temp: [-10, 40, P_FCST, ["-10", "0", "15", "30", "40"]], fcst_prec: [0, 30, P_FPREC, ["0", "10", "20", "30mm+"]], fcst_cloud: [0, 100, P_FCLOUD, ["0", "50", "100"]], fcst_rainp: [0, 100, P_FRAINP, ["0", "50", "100"]], fcst_wind: [0, 10, P_FWIND, ["0", "5", "10"]], fcst_uv: [0, 11, P_FUV, ["0", "5", "11"]], fcst_pm25: [0, 100, P_FPM, ["0", "15", "35", "75", "100"]]}[id];
    if (FX) { lo = FX[0]; hi = FX[1]; }   // 고정 눈금
    const pal = FX ? FX[2] : div ? (ind.higherIsBetter === false ? P_DIV : P_DIV.map(s => [1 - s[0], s[1]]).reverse())
      : ind.higherIsBetter === true ? P_GOOD : ind.higherIsBetter === false ? P_GOOD.map(s => [1 - s[0], s[1]]).reverse() : P_SEQ;
    const rc = vals.map(v => v == null ? "#46505e" : rgb(ramp(pal, (v - lo) / (hi - lo || 1))));
    for (let i = 0; i < N; i++) col[i] = rc[reg[i]];
    regCol = rc;
    const f = v => Math.abs(hi - lo) < 5 ? v.toFixed(2) : Math.abs(hi - lo) < 50 ? v.toFixed(1) : fmtInt(v);
    leg = {title: ind.name, sub: FX ? `${ind.unit} · 오늘 ${id === "fcst_prec" ? "합계" : id === "fcst_uv" ? "최대" : "평균"} 예보 · 시군구${D.fcstUpdated ? " · " + D.fcstUpdated.slice(0, 16).replace("T", " ") + " 기준" : ""}`  : sidoOnly ? `${ind.unit || ""} · ${ind.yearSido || ""} · 시도 단위만 공표` : `${ind.unit || ""} · ${PLAY && PLAY.id === id ? fmtPer(D.stats.series[id].p[PLAY.i]) : (ind.yearSigungu || "")} · 시군구`, grad: pal, ticks: FX ? FX[3] : [f(lo), f((lo + hi) / 2), f(hi)],
      na: vals.some(v => v == null)};
  }
  // 색별로 묶어 그리기
  const groups = new Map();
  for (let i = 0; i < N; i++) { let g = groups.get(col[i]); if (!g) groups.set(col[i], g = []); g.push(i); }
  const out = {id, ck, col, groups: [...groups], leg, regCol};
  if (!TWEEN) colorCache[ck] = out;   // 보간 중간 프레임은 캐시하지 않는다
  return out;
}

/* ── 라벨 ── */
// 광역지자체 16곳(광주·전남은 전남광주로 합침). 첫 화면에 전부 표시한다.
const SIDO_ALL = [...METRO, UNI, "경기", "강원", "충북", "충남", "전북", "경북", "경남", "제주"];
// 빌드 데이터에 시도 라벨 위치가 없으면, 그 시도 구역 라벨 중 인구 가중 중심에 가장 가까운 점을 쓴다.
function sidoLabelAt(s) {
  const d = D.sidoLabel?.[s === UNI ? "광주" : s];
  if (d) return d;
  let sx = 0, sy = 0, sw = 0; const pts = [];
  D.keys.forEach((k, r) => {
    if (regSido[r] !== s) return;
    const L = D.label[k], p = regHex[r].reduce((a, i) => a + D.pop[i], 0) + 1e-9;
    pts.push(L); sx += L[0] * p; sy += L[1] * p; sw += p;
  });
  if (!pts.length) return null;
  const cx = sx / sw, cy = sy / sw;
  let best = pts[0], bd = Infinity;
  for (const L of pts) { const q = (L[0] - cx) ** 2 + (L[1] - cy) ** 2; if (q < bd) { bd = q; best = L; } }
  return best;
}
function buildLabels() {
  const pop = D.stats?.population;
  labels = [];
  for (const s of SIDO_ALL) {
    const at = sidoLabelAt(s);
    if (!at) continue;
    const p = sidoPop(s) ?? regHex.reduce((a, h, r) => a + (regSido[r] === s ? h.reduce((x, i) => x + D.pop[i], 0) : 0), 0);
    labels.push({kind: "metro", name: s, pop: p, x: at[0], y: at[1], sido: s, pri: p * 3});
  }
  D.keys.forEach((k, r) => {
    const s = regSido[r]; if (s === "세종") return;
    const p = pop?.sigungu?.[k] ?? regHex[r].reduce((a, i) => a + D.pop[i], 0);
    const L = D.label[k];
    const gu = METRO.has(s) || (s === UNI && k.startsWith("광주|"));
    labels.push({kind: gu ? "gu" : "si", name: gu ? regName[r] : shortName(regName[r]), pop: p, x: L[0], y: L[1], sido: s, reg: r, pri: p});
  });
  labels.sort((a, b) => b.pri - a.pri);
}
function buildRiverLabels() {
  const best = {};
  for (const l of D.rivers) {
    let len = 0; for (let i = 1; i < l.c.length; i++) len += Math.hypot(l.c[i][0] - l.c[i - 1][0], l.c[i][1] - l.c[i - 1][1]);
    if (!best[l.n] || best[l.n].len < len) best[l.n] = {len, l};
  }
  riverLab = Object.entries(best).map(([n, {len, l}]) => { const m = l.c[Math.floor(l.c.length / 2)]; return {n, x: m[0], y: m[1], len}; })
    .sort((a, b) => b.len - a.len);
}

/* ── 실제 경계(벡터) ── */
function buildVectors(V) {
  if (!V) { mode = "hex"; return; }
  VEC = V;
  const mk = rings => { const p = new Path2D(); for (const a of rings) { if (a.length < 6) continue; p.moveTo(a[0] / 10, a[1] / 10); for (let i = 2; i < a.length; i += 2) p.lineTo(a[i] / 10, a[i + 1] / 10); p.closePath(); } return p; };
  const bb = rings => { let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9; for (const a of rings) for (let i = 0; i < a.length; i += 2) { const x = a[i] / 10, y = a[i + 1] / 10; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; } return [x0, y0, x1, y1]; };
  regPath = D.keys.map(k => V.regions[k] && V.regions[k].length ? mk(V.regions[k]) : null);
  regBox = D.keys.map(k => V.regions[k] && V.regions[k].length ? bb(V.regions[k]) : null);
  sidoPath = {}; sidoBox = {};
  for (const s of Object.keys(V.sido)) { sidoPath[s] = mk(V.sido[s]); sidoBox[s] = bb(V.sido[s]); }
  landPath = mk(V.land); foreignPath = mk(V.foreign);
  $("zmode").hidden = false;
  $("zlab").onclick = () => { showLabels = !showLabels; $("zlab").classList.toggle("on", showLabels); redraw(); };
  $("zmode").onclick = () => { mode = mode === "vec" ? "hex" : "vec"; $("zmode").classList.toggle("on", mode === "hex"); redraw(); };
}
function flyToBox(x0, y0, x1, y1) {
  const panelH = window.innerWidth >= 900 ? 0 : H * .6, panelW = window.innerWidth >= 900 ? 400 : 0;
  const w = Math.max(x1 - x0, 12), h = Math.max(y1 - y0, 12);
  const k = Math.min(60, Math.min((W - panelW - 40) / w, (H - 60 - panelH - 60) / h) * .85);
  flyTo((x0 + x1) / 2 + panelW / 2 / k, (y0 + y1) / 2 - (panelH - 60) / 2 / k + 30 / k, k);
}

/* ── 그리기 ── */
let raf = 0;
const redraw = () => { if (!raf) raf = requestAnimationFrame(draw); };
function hexPath(c, x, y, rr) {
  c.moveTo(x + rr * CORN[0][0], y - rr * CORN[0][1]);
  for (let e = 1; e < 6; e++) c.lineTo(x + rr * CORN[e][0], y - rr * CORN[e][1]);
  c.closePath();
}
function visible(x, y, pad) { const X = sx(x), Y = sy(y); return X > -pad && X < W + pad && Y > -pad && Y < H + pad; }

function draw() {
  raf = 0;
  const hp = R * view.k;
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  const g = ctx.createRadialGradient(W * .5, H * .6, 50, W * .5, H * .5, Math.max(W, H) * .8);
  g.addColorStop(0, "#1d4f79"); g.addColorStop(1, "#0f2d4c");
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  if (isVec()) drawVec(); else drawHex(hp);
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  // 하천
  if (D.rivers.length && (layer === "terrain" || layer === "lc" || layer === "elev" || hp > 10)) {
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    const main = new Set(["한강", "낙동강", "금강", "영산강", "섬진강", "임진강", "남한강", "북한강"]);
    for (const pass of [0, 1]) {
      ctx.beginPath();
      for (const l of D.rivers) {
        if (main.has(l.n) !== !!pass) continue;
        if (!pass && hp < 4) continue;
        const c = l.c; ctx.moveTo(sx(c[0][0]), sy(c[0][1]));
        for (let i = 1; i < c.length; i++) ctx.lineTo(sx(c[i][0]), sy(c[i][1]));
      }
      ctx.strokeStyle = layer === "terrain" ? "#4f9fd6" : "rgba(160,210,255,.75)";
      ctx.lineWidth = Math.max(pass ? 1.3 : .8, Math.min(pass ? 4.5 : 2.6, hp * (pass ? .2 : .12)));
      ctx.stroke();
    }
  }
  drawPOI(hp);
  drawRiverNames(hp);
  if (showLabels) drawLabels(hp);
  updateScale();
}
// 실제 경계 모드: 좌표를 km 그대로 쓰고 변환 행렬로 화면에 맞춤 (y축 뒤집힘)
function kT() { const k = view.k; ctx.setTransform(DPR * k, 0, 0, -DPR * k, DPR * (W / 2 - view.x * k), DPR * (H / 2 + view.y * k)); }
function kHex(x, y, rr) {
  ctx.moveTo(x + rr * CORN[0][0], y + rr * CORN[0][1]);
  for (let e = 1; e < 6; e++) ctx.lineTo(x + rr * CORN[e][0], y + rr * CORN[e][1]);
  ctx.closePath();
}
function drawVec() {
  const k = view.k, lw = w => w / k;   // CSS px → km
  const L = layerColors(layer) || layerColors("terrain");
  kT();
  ctx.fillStyle = "#33404e"; ctx.fill(foreignPath, "evenodd");
  ctx.fillStyle = "#c9b98a"; ctx.fill(landPath, "evenodd");
  ctx.save(); ctx.clip(landPath, "evenodd");
  const vx0 = view.x - W / (2 * k) - 2, vx1 = view.x + W / (2 * k) + 2, vy0 = view.y - H / (2 * k) - 2, vy1 = view.y + H / (2 * k) + 2;
  if (L.regCol) {
    for (let p = 0; p < regPath.length; p++) if (regPath[p]) { ctx.fillStyle = L.regCol[p]; ctx.fill(regPath[p], "evenodd"); }
  } else if (useBitmap()) {
    blitHexes(L);
  } else {
    for (const [c, idx] of L.groups) {
      ctx.beginPath();
      for (const i of idx) { if (cx[i] < vx0 || cx[i] > vx1 || cy[i] < vy0 || cy[i] > vy1) continue; kHex(cx[i], cy[i], R); }
      ctx.fillStyle = c; ctx.fill();
    }
  }
  ctx.restore();
  ctx.lineJoin = "round"; ctx.lineCap = "round";
  ctx.strokeStyle = layer === "terrain" ? "rgba(60,40,20,.6)" : "rgba(15,25,40,.6)"; ctx.lineWidth = lw(1.4);
  for (const p of regPath) if (p) ctx.stroke(p);
  ctx.strokeStyle = layer === "terrain" ? "rgba(120,30,25,.9)" : "rgba(10,18,30,.95)"; ctx.lineWidth = lw(Math.max(2.4, Math.min(4, R * view.k * .22)));
  for (const s in sidoPath) ctx.stroke(sidoPath[s]);
  ctx.strokeStyle = "rgba(8,22,40,.85)"; ctx.lineWidth = lw(1.6); ctx.stroke(landPath);
  ctx.strokeStyle = "rgba(20,28,38,.7)"; ctx.lineWidth = lw(1); ctx.stroke(foreignPath);
  if (sel) {
    const path = sel.type === "reg" ? regPath[sel.reg] : sidoPath[sel.sido];
    if (path) {
      ctx.strokeStyle = "rgba(0,0,0,.5)"; ctx.lineWidth = lw(5); ctx.stroke(path);
      ctx.strokeStyle = "#f4d58d"; ctx.lineWidth = lw(2.4); ctx.stroke(path);
    }
  }
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
}
function drawHex(hp) {
  const rr = hp + .45;
  // 얕은 바다 2겹
  for (const [arr, c] of [[ring2, "#235f8d"], [ring1, "#2f75a5"]]) {
    ctx.beginPath();
    for (const [x, y] of arr) if (visible(x, y, hp * 2)) hexPath(ctx, sx(x), sy(y), rr);
    ctx.fillStyle = c; ctx.fill();
  }
  // 안개(이웃나라)
  ctx.beginPath();
  for (const [x, y] of fogC) if (visible(x, y, hp * 2)) hexPath(ctx, sx(x), sy(y), rr);
  ctx.fillStyle = "#33404e"; ctx.fill();
  if (hp > 5) { ctx.strokeStyle = "rgba(0,0,0,.18)"; ctx.lineWidth = 1; ctx.stroke(); }
  // 땅
  const L = layerColors(layer) || layerColors("terrain");
  if (useBitmap()) blitHexes(L);
  else for (const [c, idx] of L.groups) {
    ctx.beginPath();
    for (const i of idx) if (visible(cx[i], cy[i], hp * 2)) hexPath(ctx, sx(cx[i]), sy(cy[i]), rr);
    ctx.fillStyle = c; ctx.fill();
  }
  if (hp > 6) {
    ctx.beginPath();
    for (let i = 0; i < N; i++) if (visible(cx[i], cy[i], hp * 2)) hexPath(ctx, sx(cx[i]), sy(cy[i]), hp);
    ctx.strokeStyle = `rgba(20,25,20,${Math.min(.22, (hp - 6) / 40 + .06)})`; ctx.lineWidth = 1; ctx.stroke();
  }
  if (layer === "terrain" && hp >= 9) drawGlyphs(hp);
  // 경계
  segs(coastSeg, "rgba(8,22,40,.75)", Math.max(1, Math.min(2.2, hp * .12)));
  if (hp > 2.5) segs(sggSeg, layer === "terrain" ? "rgba(60,40,20,.55)" : "rgba(15,25,40,.45)", Math.max(.6, Math.min(1.6, hp * .07)), hp > 8 ? [Math.max(2, hp * .3), Math.max(2, hp * .2)] : null);
  segs(sidoSeg, layer === "terrain" ? "rgba(120,30,25,.85)" : "rgba(10,18,30,.9)", Math.max(1.2, Math.min(3, hp * .16)));
  if (selSeg) {
    segs(selSeg, "rgba(0,0,0,.5)", Math.max(4, Math.min(7, hp * .4)));
    segs(selSeg, "#f4d58d", Math.max(2, Math.min(3.5, hp * .2)));
  }
  if (selHex >= 0) {
    ctx.beginPath(); hexPath(ctx, sx(cx[selHex]), sy(cy[selHex]), hp);
    ctx.strokeStyle = "#fff"; ctx.lineWidth = 2.5; ctx.stroke();
  }
}
// 축소 화면: 헥스 7천여 칸을 레이어별로 한 번만 비트맵에 그려 두고 통째로 축소해 붙인다.
// 지역 대표색으로 뭉개지 않고 모든 헥스 값을 그대로 보여주면서, 수백 가지 색을 매 프레임 따로 채우는 비용을 피한다.
const BM_RES = 3;   // 비트맵 해상도(px/km)
const bmCache = {};
const useBitmap = () => !TWEEN && view.k * DPR <= BM_RES * 1.3;
function hexBitmap(L) {
  const bk = L.ck || L.id;
  if (bmCache[bk]) return bmCache[bk];
  for (const k in bmCache) delete bmCache[k];   // 비트맵은 큰 캔버스라 최신 하나만 보관
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  for (let i = 0; i < N; i++) { if (cx[i] < x0) x0 = cx[i]; if (cx[i] > x1) x1 = cx[i]; if (cy[i] < y0) y0 = cy[i]; if (cy[i] > y1) y1 = cy[i]; }
  x0 -= R + 1; y0 -= R + 1; x1 += R + 1; y1 += R + 1;
  const c = document.createElement("canvas");
  c.width = Math.ceil((x1 - x0) * BM_RES); c.height = Math.ceil((y1 - y0) * BM_RES);
  const g = c.getContext("2d");
  const rr = R + .5 / BM_RES;   // 이웃 칸과 반 픽셀 겹쳐 틈 방지
  for (const [col, idx] of L.groups) {
    g.beginPath();
    for (const i of idx) {
      const X = (cx[i] - x0) * BM_RES, Y = (y1 - cy[i]) * BM_RES, r = rr * BM_RES;
      g.moveTo(X + r * CORN[0][0], Y - r * CORN[0][1]);
      for (let e = 1; e < 6; e++) g.lineTo(X + r * CORN[e][0], Y - r * CORN[e][1]);
      g.closePath();
    }
    g.fillStyle = col; g.fill();
  }
  return bmCache[bk] = {c, x0, y1};
}
function blitHexes(L) {
  const b = hexBitmap(L), k = view.k;
  ctx.save();
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = "high";
  ctx.drawImage(b.c, sx(b.x0), sy(b.y1), b.c.width / BM_RES * k, b.c.height / BM_RES * k);
  ctx.restore();
}
function segs(a, color, w, dash) {
  ctx.beginPath();
  const m = 40;
  for (let i = 0; i < a.length; i += 4) {
    const X1 = sx(a[i]), Y1 = sy(a[i + 1]);
    if (X1 < -m || X1 > W + m || Y1 < -m || Y1 > H + m) continue;
    ctx.moveTo(X1, Y1); ctx.lineTo(sx(a[i + 2]), sy(a[i + 3]));
  }
  ctx.setLineDash(dash || []); ctx.strokeStyle = color; ctx.lineWidth = w; ctx.lineCap = "round"; ctx.stroke(); ctx.setLineDash([]);
}

function drawGlyphs(hp) {
  const P = {tree: new Path2D(), hill: new Path2D(), mount: new Path2D(), snow: new Path2D(), farm: new Path2D(), city: new Path2D(), wave: new Path2D()};
  const s = hp;
  for (let i = 0; i < N; i++) {
    if (!visible(cx[i], cy[i], hp)) continue;
    const X = sx(cx[i]), Y = sy(cy[i]), t = terrain[i], h = hash(i), h2 = hash(i + 7777);
    if (t === T.FOREST || t === T.FHILLS) {
      const n = t === T.FOREST ? 3 : 2;
      for (let j = 0; j < n; j++) {
        const ox = (j - (n - 1) / 2) * s * .42 + (h - .5) * s * .15, oy = (j % 2 ? -.14 : .16) * s + (t === T.FHILLS ? .18 * s : 0);
        const tx = X + ox, ty = Y + oy, th = s * .38, tw = s * .17;
        P.tree.moveTo(tx, ty - th); P.tree.lineTo(tx + tw, ty); P.tree.lineTo(tx - tw, ty); P.tree.closePath();
      }
    }
    if (t === T.HILLS || t === T.FHILLS) {
      const by = Y + (t === T.FHILLS ? -.12 : .12) * s;
      P.hill.moveTo(X - s * .55, by); P.hill.quadraticCurveTo(X - s * .25, by - s * .42, X + s * .02, by);
      P.hill.moveTo(X - s * .1, by + s * .02); P.hill.quadraticCurveTo(X + s * .22, by - s * .34, X + s * .52, by + s * .02);
    }
    if (t === T.MOUNT || t === T.SNOW) {
      const bx = X + (h - .5) * s * .2, by = Y + s * .4, mh = s * (t === T.SNOW ? .95 : .78), mw = s * .55;
      P.mount.moveTo(bx - mw, by); P.mount.lineTo(bx, by - mh); P.mount.lineTo(bx + mw, by); P.mount.closePath();
      P.mount.moveTo(bx + mw * .35, by); P.mount.lineTo(bx + mw * .8, by - mh * .55); P.mount.lineTo(bx + mw * 1.2, by); P.mount.closePath();
      if (t === T.SNOW || (D.elev && D.elev.max[i] > 1350)) {
        P.snow.moveTo(bx, by - mh); P.snow.lineTo(bx + mw * .3, by - mh * .7); P.snow.lineTo(bx + mw * .08, by - mh * .76);
        P.snow.lineTo(bx - mw * .1, by - mh * .66); P.snow.lineTo(bx - mw * .3, by - mh * .7); P.snow.closePath();
      }
    }
    if (t === T.FARM && s > 11) {
      for (let j = -1; j <= 1; j++) { const yy = Y + j * s * .26 + (h - .5) * s * .1; P.farm.moveTo(X - s * .42, yy + s * .08); P.farm.lineTo(X + s * .42, yy - s * .08); }
    }
    if (t === T.URBAN || t === T.TOWN) {
      const n = t === T.URBAN ? 5 : 2;
      for (let j = 0; j < n; j++) {
        const a = (j / n + h) * Math.PI * 2, rd = j === 0 ? 0 : s * .34;
        const bw = s * (.13 + .06 * ((j + h2 * 3) % 1)), bh = s * (.16 + .22 * hash(i * 13 + j));
        const bx = X + Math.cos(a) * rd, by = Y + Math.sin(a) * rd * .8 + s * .1;
        P.city.rect(bx - bw / 2, by - bh, bw, bh);
      }
    }
    if (t === T.LAKE) {
      for (const dy of [-.15, .15]) { const yy = Y + dy * s; P.wave.moveTo(X - s * .35, yy); P.wave.quadraticCurveTo(X - s * .17, yy - s * .14, X, yy); P.wave.quadraticCurveTo(X + s * .17, yy + s * .14, X + s * .35, yy); }
    }
  }
  const lw = Math.max(1, s * .07);
  ctx.lineJoin = "round"; ctx.lineCap = "round";
  ctx.fillStyle = "#24572e"; ctx.fill(P.tree); ctx.strokeStyle = "rgba(10,40,15,.5)"; ctx.lineWidth = lw * .6; ctx.stroke(P.tree);
  ctx.strokeStyle = "rgba(60,70,30,.75)"; ctx.lineWidth = lw * 1.2; ctx.stroke(P.hill);
  ctx.fillStyle = "#6a5a48"; ctx.fill(P.mount); ctx.strokeStyle = "rgba(40,30,20,.6)"; ctx.lineWidth = lw * .7; ctx.stroke(P.mount);
  ctx.fillStyle = "#f4f4f0"; ctx.fill(P.snow);
  ctx.strokeStyle = "rgba(150,120,40,.55)"; ctx.lineWidth = lw * .8; ctx.stroke(P.farm);
  ctx.fillStyle = "rgba(120,80,80,.75)"; ctx.fill(P.city);
  ctx.strokeStyle = "rgba(220,240,255,.75)"; ctx.lineWidth = lw * .8; ctx.stroke(P.wave);
}

function icon(type, X, Y, r) {
  ctx.save(); ctx.translate(X, Y);
  ctx.beginPath(); ctx.arc(0, 0, r, 0, Math.PI * 2);
  ctx.fillStyle = {air: "#f2f4f7", port: "#f2f4f7", nuke: "#f6d046", dam: "#f2f4f7", peak: "#f2f4f7"}[type];
  ctx.shadowColor = "rgba(0,0,0,.5)"; ctx.shadowBlur = 4; ctx.fill(); ctx.shadowBlur = 0;
  ctx.lineWidth = 1.2; ctx.strokeStyle = "rgba(0,0,0,.35)"; ctx.stroke();
  const u = r / 10; ctx.fillStyle = "#1f2a3a"; ctx.strokeStyle = "#1f2a3a";
  ctx.beginPath();
  if (type === "air") {   // 비행기
    ctx.rotate(-Math.PI / 4);
    ctx.moveTo(0, -7 * u); ctx.quadraticCurveTo(1.3 * u, -7 * u, 1.3 * u, -4 * u); ctx.lineTo(1.3 * u, -1.5 * u); ctx.lineTo(7 * u, 1.5 * u); ctx.lineTo(7 * u, 3 * u);
    ctx.lineTo(1.3 * u, 1.5 * u); ctx.lineTo(1.1 * u, 4.6 * u); ctx.lineTo(3 * u, 6 * u); ctx.lineTo(3 * u, 7 * u); ctx.lineTo(0, 6.2 * u);
    ctx.lineTo(-3 * u, 7 * u); ctx.lineTo(-3 * u, 6 * u); ctx.lineTo(-1.1 * u, 4.6 * u); ctx.lineTo(-1.3 * u, 1.5 * u); ctx.lineTo(-7 * u, 3 * u);
    ctx.lineTo(-7 * u, 1.5 * u); ctx.lineTo(-1.3 * u, -1.5 * u); ctx.lineTo(-1.3 * u, -4 * u); ctx.quadraticCurveTo(-1.3 * u, -7 * u, 0, -7 * u); ctx.fill();
  } else if (type === "port") {   // 닻
    ctx.lineWidth = 1.6 * u; ctx.lineCap = "round";
    ctx.arc(0, -4.6 * u, 1.6 * u, 0, Math.PI * 2); ctx.moveTo(0, -3 * u); ctx.lineTo(0, 6 * u);
    ctx.moveTo(-3.5 * u, -1 * u); ctx.lineTo(3.5 * u, -1 * u);
    ctx.moveTo(-5.5 * u, 2 * u); ctx.quadraticCurveTo(-4.5 * u, 6.5 * u, 0, 6 * u); ctx.quadraticCurveTo(4.5 * u, 6.5 * u, 5.5 * u, 2 * u); ctx.stroke();
  } else if (type === "nuke") {   // 방사능 표지
    for (let j = 0; j < 3; j++) { const a0 = -Math.PI / 2 + j * 2 * Math.PI / 3 - Math.PI / 6; ctx.moveTo(0, 0); ctx.arc(0, 0, 7.2 * u, a0, a0 + Math.PI / 3); ctx.closePath(); }
    ctx.fill(); ctx.beginPath(); ctx.arc(0, 0, 2.2 * u, 0, Math.PI * 2); ctx.fillStyle = "#f6d046"; ctx.fill();
    ctx.beginPath(); ctx.arc(0, 0, 1.4 * u, 0, Math.PI * 2); ctx.fillStyle = "#1f2a3a"; ctx.fill();
  } else if (type === "dam") {   // 물방울
    ctx.fillStyle = "#2f80c8"; ctx.moveTo(0, -7 * u); ctx.bezierCurveTo(4 * u, -2 * u, 5.5 * u, 1 * u, 5.5 * u, 2.5 * u);
    ctx.arc(0, 2.5 * u, 5.5 * u, 0, Math.PI); ctx.bezierCurveTo(-5.5 * u, 1 * u, -4 * u, -2 * u, 0, -7 * u); ctx.fill();
  } else if (type === "peak") {
    ctx.fillStyle = "#6a5a48"; ctx.moveTo(-6.5 * u, 4.5 * u); ctx.lineTo(-1 * u, -5 * u); ctx.lineTo(2 * u, 0); ctx.lineTo(3.5 * u, -2 * u); ctx.lineTo(7 * u, 4.5 * u); ctx.closePath(); ctx.fill();
    ctx.beginPath(); ctx.fillStyle = "#fff"; ctx.moveTo(-1 * u, -5 * u); ctx.lineTo(.9 * u, -1.8 * u); ctx.lineTo(-.6 * u, -2.6 * u); ctx.lineTo(-2.6 * u, -2.2 * u); ctx.closePath(); ctx.fill();
  }
  ctx.restore();
}
function drawPOI(hp) {
  if (!D.poi) return;
  const r = Math.max(8, Math.min(13, hp * .55));
  ctx.textAlign = "center"; ctx.textBaseline = "middle";
  for (const [t, nm, x, y, h] of D.poi) {
    if (!visible(x, y, 30)) continue;
    const X = sx(x), Y = sy(y);
    if (t === "sea") {
      if (hp > 24) continue;
      ctx.font = `italic 600 ${Math.max(13, Math.min(22, hp * 2.2))}px "Pretendard Variable",sans-serif`;
      ctx.fillStyle = "rgba(190,220,245,.38)"; ctx.fillText(nm, X, Y); continue;
    }
    const need = {air: 5, port: 6, nuke: 5, dam: 7, peak: 4.5}[t];
    if (hp < need) continue;
    icon(t, X, Y, r);
    if (hp >= 14 && (t === "peak" || hp >= 22)) {
      ctx.font = `600 11px "Pretendard Variable",sans-serif`;
      const s = t === "peak" ? `${nm} ${fmtInt(h)}m` : nm;
      ctx.lineWidth = 3; ctx.strokeStyle = "rgba(10,20,35,.85)"; ctx.strokeText(s, X, Y + r + 9);
      ctx.fillStyle = "#e9eef5"; ctx.fillText(s, X, Y + r + 9);
    }
  }
}
function drawRiverNames(hp) {
  if (hp < 9 || !riverLab.length) return;
  ctx.font = `italic 700 ${Math.min(15, 9 + hp * .2)}px "Pretendard Variable",sans-serif`;
  ctx.textAlign = "center"; ctx.textBaseline = "middle";
  for (const r of riverLab) {
    if (r.len < 25 && hp < 18) continue;
    if (!visible(r.x, r.y, 0)) continue;
    const X = sx(r.x), Y = sy(r.y);
    ctx.lineWidth = 3.5; ctx.strokeStyle = "rgba(10,30,55,.8)"; ctx.strokeText(r.n, X, Y);
    ctx.fillStyle = "#a9dcff"; ctx.fillText(r.n, X, Y);
  }
}
function minHpFor(l) {
  // 시군구 라벨은 확대할수록 나타난다(작은 시군구일수록 더 확대해야). 겹치면 drawLabels에서 생략한다.
  if (l.kind === "metro") return 0;
  if (l.kind === "gu") return l.pop > 4e5 ? 4.1 : 4.8;
  const p = l.pop || 0;
  return p >= 5e5 ? 3.9 : p >= 2.5e5 ? 4.1 : p >= 1e5 ? 4.4 : p >= 5e4 ? 4.7 : 5.0;
}
let placed = [];
// 광역지자체를 먼저 인구 적은 순으로 그린다(큰 곳이 위에 오도록). 시군구 라벨은 그 뒤에 그리며 광역 라벨과 겹치면 생략한다.
function box0(x, y, w, h) { return [x - 2, y - 2, x + w + 2, y + h + 8]; }
function drawOrder() {
  const small = labels.filter(l => l.kind !== "metro");
  const big = labels.filter(l => l.kind === "metro").sort((a, b) => a.pop - b.pop);
  return [...big, ...small];
}
// 화면 좌표 한 점이 지정한 시군구(reg) 안에 있는지 (헥스 단위로 판정)
function inOwnRegion(px, py, r) {
  const wx = (px - W / 2) / view.k + view.x, wy = -(py - H / 2) / view.k + view.y;
  // 헥스 폭(R 기준)에 맞춘 좌표 역변환: ctr(q,r) = [R·√3·(q + r/2), 1.5·R·r]
  const rr = Math.round(wy / (1.5 * R)), qq = Math.round(wx / (R * S3) - rr / 2);
  const i = keyIdx.get(hkey(qq, rr));
  return i !== undefined && reg[i] === r;
}
function drawLabels(hp) {
  placed = [];
  const boxes = [];
  ctx.textBaseline = "middle";
  const PCK = window.innerWidth >= 900 ? 1.25 : 1;   // PC 모니터: 지도 라벨 글자 키움
  const fs = (hp < 4 ? 11.5 : 12.5) * PCK;
  for (const l of drawOrder()) {
    if (hp < minHpFor(l)) continue;
    if (l.kind === "metro" && hp > 30 && l.name !== "세종") continue;
    if (!visible(l.x, l.y, 40)) continue;
    const X = sx(l.x), Y = sy(l.y);
    const big = l.kind === "metro";
    const f1 = `700 ${big ? fs + 1.5 : fs}px "Pretendard Variable",sans-serif`, f2 = `500 ${fs - 1.5}px "Pretendard Variable",sans-serif`;
    ctx.font = f1; const w1 = ctx.measureText(l.name).width;
    const ps = man(l.pop); ctx.font = f2; const w2 = ctx.measureText(ps).width;
    // 이름(위)·인구(아래) 두 줄 글자 라벨: 배경 알약 없이 글자만 두고, 점에서 짧은 선으로 잇는다
    const h = big ? 36 : 31, w = Math.max(w1, w2) + 8;
    // 광역지자체: 라벨 중심을 제 위치(점)에 맞춘다. 오프셋 없이 두고 겹치면 인구 많은 쪽이 위에 온다(drawOrder).
    // 화면 가장자리에서만 잘리지 않도록 가로만 안으로 민다.
    let bx = X - w / 2, by = Y - h / 2, box = null, lead = false;
    if (big) {
      bx = Math.min(Math.max(X - w / 2, 6), Math.max(6, W - w - 6));
      box = [bx - 2, by - 2, bx + w + 2, by + h + 8];
    } else {
      // 시군구: 위·아래·좌·우 순으로 겹치지 않는 자리를 찾되, 알약 중심이 자기 시군구 안에 있어야 한다
      const cands = [[X - w / 2, Y - h - 6], [X - w / 2, Y + 6], [X + 7, Y - h / 2], [X - w - 7, Y - h / 2],
                     [X + 7, Y - h - 6], [X - w - 7, Y - h - 6], [X + 7, Y + 6], [X - w - 7, Y + 6]];
      for (const [cx0, cy0] of cands) {
        const b0 = box0(cx0, cy0, w, h);
        if (boxes.some(b => !(b0[2] < b[0] || b0[0] > b[2] || b0[3] < b[1] || b0[1] > b[3]))) continue;
        if (!inOwnRegion(cx0 + w / 2, cy0 + h / 2, l.reg)) continue;
        bx = cx0; by = cy0; box = b0; lead = cx0 !== X - w / 2 || cy0 !== Y - h - 6;
        break;
      }
    }
    if (!box) continue;
    boxes.push(box);
    const on = sel && ((sel.type === "sido" && l.kind === "metro" && sel.sido === l.sido) || (sel.type === "reg" && l.reg === sel.reg));
    // 점과 라벨을 잇는 선 (초록 강조색)
    const nx = Math.min(Math.max(X, bx), bx + w), ny = Math.min(Math.max(Y, by), by + h);
    ctx.beginPath(); ctx.moveTo(X, Y); ctx.lineTo(nx, ny); ctx.lineWidth = 1.4; ctx.strokeStyle = "#28cc95"; ctx.stroke();
    // 위치 점
    ctx.beginPath(); ctx.arc(X, Y, big ? 4 : 3, 0, Math.PI * 2); ctx.fillStyle = "#28cc95"; ctx.fill();
    ctx.lineWidth = 1.2; ctx.strokeStyle = "rgba(10,20,35,.9)"; ctx.stroke();
    // 글자: 이름(흰색) 위, 인구(금색) 아래. 가독성을 위해 그림자
    ctx.textAlign = "left"; ctx.shadowColor = "rgba(0,0,0,.85)"; ctx.shadowBlur = 4;
    ctx.lineJoin = "round"; ctx.lineWidth = 3; ctx.strokeStyle = "rgba(8,14,24,.9)";
    ctx.font = f1; ctx.strokeText(l.name, bx + 2, by + (big ? 10 : 8)); ctx.fillStyle = on ? "#f4d58d" : "#ffffff"; ctx.fillText(l.name, bx + 2, by + (big ? 10 : 8));
    ctx.font = f2; ctx.strokeText(ps, bx + 2, by + h - (big ? 8 : 6)); ctx.fillStyle = "#f4c24a"; ctx.fillText(ps, bx + 2, by + h - (big ? 8 : 6));
    ctx.shadowBlur = 0;
    placed.push({l, box: [bx, by, bx + w, by + h + 8]});
  }
}
function star(x, y, r) {
  ctx.beginPath();
  for (let j = 0; j < 10; j++) { const a = -Math.PI / 2 + j * Math.PI / 5, rr = j % 2 ? r * .45 : r; ctx.lineTo(x + Math.cos(a) * rr, y + Math.sin(a) * rr); }
  ctx.closePath(); ctx.fillStyle = "#fff"; ctx.fill();
}
function updateScale() {
  const target = 110 / view.k; const nice = [1, 2, 5, 10, 20, 50, 100, 200];
  let v = nice[0]; for (const n of nice) if (n <= target) v = n;
  $("scale").querySelector("i").style.width = v * view.k + "px";
  $("scale").querySelector("span").textContent = v + " km";
}

/* ── 화면 크기·보기 ── */
function resize() {
  DPR = Math.min(2, window.devicePixelRatio || 1);
  W = cv.clientWidth; H = cv.clientHeight;
  cv.width = W * DPR; cv.height = H * DPR; redraw();
}
function fit(x0, y0, x1, y1, padTop = 70, padBot = 120) {
  const w = x1 - x0, h = y1 - y0;
  const availH = H - padTop - padBot, availW = W - 30;
  view.k = Math.min(availW / w, availH / h);
  view.x = (x0 + x1) / 2;
  view.y = (y0 + y1) / 2 + ((padBot - padTop) / 2) / view.k;
  clampView(); redraw();
}
function fitAll() {
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  for (let i = 0; i < N; i++) { if (regName[reg[i]] === "울릉군") continue; x0 = Math.min(x0, cx[i]); x1 = Math.max(x1, cx[i]); y0 = Math.min(y0, cy[i]); y1 = Math.max(y1, cy[i]); }
  fit(x0, y0, x1, y1);
}
function clampView() {
  view.k = Math.max(.35, Math.min(60, view.k));
  view.x = Math.max(-50, Math.min(800, view.x)); view.y = Math.max(-50, Math.min(900, view.y));
}
function zoomAt(f, X = W / 2, Y = H / 2) {
  const x = wx(X), y = wy(Y);
  view.k *= f; clampView();
  view.x = x - (X - W / 2) / view.k; view.y = y + (Y - H / 2) / view.k; clampView(); redraw();
}
let anim = 0;
function flyTo(x, y, k) {
  cancelAnimationFrame(anim);
  const s = {...view}, t0 = performance.now(), dur = 550;
  const step = t => {
    const u = Math.min(1, (t - t0) / dur), e = u < .5 ? 2 * u * u : 1 - (-2 * u + 2) ** 2 / 2;
    const lk = Math.log(s.k) + (Math.log(k) - Math.log(s.k)) * e;
    view.k = Math.exp(lk); view.x = s.x + (x - s.x) * e; view.y = s.y + (y - s.y) * e; redraw();
    if (u < 1) anim = requestAnimationFrame(step);
  };
  anim = requestAnimationFrame(step);
}
function flyToHexes(list) {
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  for (const i of list) { x0 = Math.min(x0, cx[i]); x1 = Math.max(x1, cx[i]); y0 = Math.min(y0, cy[i]); y1 = Math.max(y1, cy[i]); }
  const panelH = window.innerWidth >= 900 ? 0 : H * .6, panelW = window.innerWidth >= 900 ? 400 : 0;
  const w = Math.max(x1 - x0, 12), h = Math.max(y1 - y0, 12);
  const k = Math.min(60, Math.min((W - panelW - 40) / w, (H - 60 - panelH - 60) / h) * .85);
  flyTo((x0 + x1) / 2 + panelW / 2 / k, (y0 + y1) / 2 - (panelH - 60) / 2 / k + 30 / k, k);
}

/* ── 입력 ── */
const ptr = new Map(); let gesture = null, moved = 0, lastTap = 0;
cv.addEventListener("pointerdown", e => {
  cv.setPointerCapture(e.pointerId); ptr.set(e.pointerId, {x: e.clientX, y: e.clientY});
  cancelAnimationFrame(anim);
  if (ptr.size === 1) { gesture = {type: "pan", x: e.clientX, y: e.clientY, vx: view.x, vy: view.y}; moved = 0; cv.classList.add("drag"); }
  else if (ptr.size === 2) {
    const [a, b] = [...ptr.values()];
    gesture = {type: "pinch", d: Math.hypot(a.x - b.x, a.y - b.y), k: view.k, mx: (a.x + b.x) / 2, my: (a.y + b.y) / 2,
      wx: wx((a.x + b.x) / 2), wy: wy((a.y + b.y) / 2)};
    moved = 99;
  }
});
cv.addEventListener("pointermove", e => {
  if (!ptr.has(e.pointerId)) return;
  ptr.set(e.pointerId, {x: e.clientX, y: e.clientY});
  if (gesture?.type === "pan" && ptr.size === 1) {
    const dx = e.clientX - gesture.x, dy = e.clientY - gesture.y; moved = Math.max(moved, Math.hypot(dx, dy));
    view.x = gesture.vx - dx / view.k; view.y = gesture.vy + dy / view.k; clampView(); redraw();
  } else if (gesture?.type === "pinch" && ptr.size === 2) {
    const [a, b] = [...ptr.values()];
    const d = Math.hypot(a.x - b.x, a.y - b.y), mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
    view.k = gesture.k * d / gesture.d; clampView();
    view.x = gesture.wx - (mx - W / 2) / view.k; view.y = gesture.wy + (my - H / 2) / view.k; clampView(); redraw();
  }
});
function endPtr(e) {
  if (!ptr.has(e.pointerId)) return;
  ptr.delete(e.pointerId);
  if (ptr.size === 0) {
    cv.classList.remove("drag");
    if (gesture?.type === "pan" && moved < 6) {
      const now = performance.now();
      if (now - lastTap < 300) { zoomAt(2, e.clientX, e.clientY); lastTap = 0; }
      else { lastTap = now; tap(e.clientX, e.clientY); }
    }
    gesture = null;
  } else if (ptr.size === 1) {
    const [a] = [...ptr.values()]; gesture = {type: "pan", x: a.x, y: a.y, vx: view.x, vy: view.y};
  }
}
cv.addEventListener("pointerup", endPtr); cv.addEventListener("pointercancel", endPtr);
cv.addEventListener("wheel", e => { e.preventDefault(); zoomAt(Math.exp(-e.deltaY * (e.ctrlKey ? .01 : .0018)), e.clientX, e.clientY); }, {passive: false});
$("zin").onclick = () => zoomAt(1.6); $("zout").onclick = () => zoomAt(1 / 1.6); $("zfit").onclick = () => fitAll();

function tap(X, Y) {
  for (const p of placed) {
    const b = p.box;
    if (X >= b[0] && X <= b[2] && Y >= b[1] && Y <= b[3]) {
      if (p.l.kind === "metro") selectSido(p.l.sido, true); else selectReg(p.l.reg, -1, true);
      return;
    }
  }
  if (isVec()) {
    const x = wx(X), y = wy(Y); let f = -1;
    for (let p = 0; p < regPath.length; p++) {
      const b = regBox[p]; if (!b || x < b[0] || x > b[2] || y < b[1] || y > b[3]) continue;
      if (hctx.isPointInPath(regPath[p], x, y, "evenodd")) { f = p; break; }
    }
    if (f < 0) { closePanel(); return; }
    const s = regSido[f];
    if (METRO.has(s) && s !== "세종" && R * view.k < 7) selectSido(s, false); else selectReg(f, -1, false);
    return;
  }
  const [q, r] = axial(wx(X), wy(Y));
  const i = keyIdx.get(hkey(q, r));
  if (i === undefined) { closePanel(); return; }
  const s = regSido[reg[i]];
  if (METRO.has(s) && s !== "세종" && R * view.k < 7) selectSido(s, false, i);
  else selectReg(reg[i], i, false);
}

/* ── 선택·패널 ── */
function edgesOf(set) {
  const out = [];
  for (const i of set.list) for (let e = 0; e < 6; e++) {
    const j = keyIdx.get(hkey(D.q[i] + DIRS[e][0], D.r[i] + DIRS[e][1]));
    if (j !== undefined && set.has(j)) continue;
    const a = CORN[e], b = CORN[(e + 1) % 6];
    out.push(cx[i] + R * a[0], cy[i] + R * a[1], cx[i] + R * b[0], cy[i] + R * b[1]);
  }
  return Float32Array.from(out);
}
function hexSet(list) { const s = new Set(list); s.list = list; return s; }
function selectReg(r, hexI = -1, fly = false) {
  sel = {type: "reg", reg: r, sido: regSido[r]}; selHex = hexI;
  selSeg = isVec() ? null : edgesOf(hexSet(regHex[r]));
  renderPanel();
  if (fly) { if (isVec() && regBox[r]) flyToBox(...regBox[r]); else flyToHexes(regHex[r]); }
  redraw(); setHash();
}
function selectSido(s, fly = false, hexI = -1) {
  const list = []; D.keys.forEach((k, r) => { if (regSido[r] === s) list.push(...regHex[r]); });
  sel = {type: "sido", sido: s}; selHex = hexI;
  selSeg = isVec() ? null : edgesOf(hexSet(list));
  renderPanel();
  if (fly) { if (isVec() && sidoBox[s]) flyToBox(...sidoBox[s]); else flyToHexes(list); }
  redraw(); setHash();
}
function closePanel() { sel = null; selHex = -1; selSeg = null; $("panel").hidden = true; $("app").classList.remove("pop"); redraw(); setHash(); }
$("panelX").onclick = closePanel;
$("grab").onclick = () => $("panel").classList.toggle("min");

function aggHex(list) {
  const A = D.meta.hexAreaKm2;
  let pop = 0, e = 0, mx = 0, mxI = -1, t = 0, tn = 0, p = 0, pn = 0; const lc = [0, 0, 0, 0, 0];
  for (const i of list) {
    pop += D.pop[i];
    if (D.elev) { e += D.elev.mean[i]; if (D.elev.max[i] > mx) { mx = D.elev.max[i]; mxI = i; } }
    if (D.lc) D.lc[i].forEach((v, j) => lc[j] += v);
    if (D.temp && D.temp[i] != null) { t += D.temp[i]; tn++; }
    if (D.prec && D.prec[i] != null) { p += D.prec[i]; pn++; }
  }
  const lt = lc.reduce((a, b) => a + b, 0) || 1;
  return {n: list.length, km2: list.length * A, pop, elev: D.elev ? e / list.length : null, max: D.elev ? mx : null, maxI: mxI,
    lc: D.lc ? lc.map(v => v / lt * 100) : null, temp: tn ? t / tn : null, prec: pn ? p / pn : null};
}
const STAT_ROWS = [["aging", "고령인구 비율"], ["birth", "합계출산율"], ["popchg", "인구 증감률"], ["median_age", "중위연령"],
  ["fiscal_indep", "재정자립도"], ["employment", "고용률"], ["wage", "근로자 평균 급여"], ["single_hh", "1인가구 비율"], ["biz_per_pop", "천 명당 사업자"]];
function fmtStat(id, v) {
  if (v == null) return "–";
  const ind = findInd(id); const u = ind?.unit || "";
  if (id === "birth") return v.toFixed(2) + "명";
  if (id === "wage") return fmtInt(v) + "만원";
  if (id === "popchg") return (v > 0 ? "+" : "") + v.toFixed(1) + "‰";
  if (u === "%") return v.toFixed(1) + "%";
  if (u === "세") return v.toFixed(1) + "세";
  return (Math.abs(v) < 10 ? v.toFixed(2) : v.toFixed(1)) + (u && u.length < 4 ? u : "");
}
function rankOf(id, key) {
  const V = D.keys.map(k => [k, statValue(id, k)]).filter(a => a[1] != null);
  const v = statValue(id, key); if (v == null) return "";
  const ind = findInd(id);
  const higher = ind?.higherIsBetter !== false;
  V.sort((a, b) => higher ? b[1] - a[1] : a[1] - b[1]);
  const rk = V.findIndex(a => a[0] === key) + 1;
  return `${V.length}곳 중 ${rk}위`;
}
function lcBlock(a) {
  if (!a.lc) return "";
  const bar = a.lc.map((v, j) => `<i style="width:${v}%;background:${LC_COLS[j]}"></i>`).join("");
  const lab = a.lc.map((v, j) => v >= .5 ? `<span><i style="background:${LC_COLS[j]}"></i>${LC_NAMES[j]} ${v.toFixed(0)}%</span>` : "").join("");
  return `<div class="lcbar">${bar}</div><div class="lclab">${lab}</div>`;
}
function renderPanel() {
  const P = $("panel"), body = $("pbody");
  const pop = D.stats?.population, yr = pop?.year || "";
  let html = "";
  let list, key = null, title, sub, crumb = "";
  if (sel.type === "sido") {
    const s = sel.sido; list = [];
    const regs = D.keys.map((k, r) => r).filter(r => regSido[r] === s);
    regs.forEach(r => list.push(...regHex[r]));
    title = SIDO_FULL[s];
    sub = s === UNI ? `통합특별시(2026.7 출범) · ${regs.length}개 구·시·군` : `${METRO.has(s) ? "특별·광역시" : "도"} · ${regs.length}개 ${METRO.has(s) ? "구·군" : "시·군"}`;
    const a = aggHex(list), P0 = sidoPop(s) ?? a.pop;
    html += `<h3>${title}</h3><div class="sub">${sub}</div>`;
    html += `<div class="sec"><h5>주민</h5>${row("인구", yr, fmtInt(P0) + "명", share(P0))}${row("인구밀도", "", fmtInt(P0 / a.km2) + "명/km²")}`;
    let anyApprox = false;
    for (const [id, nm] of STAT_ROWS) { const v = sidoStat(id, s); if (v != null) { if (v.approx) anyApprox = true; html += row(nm, findInd(id)?.yearSido, (v.approx ? "≈" : "") + fmtStat(id, +v), "", id === layer); } }
    if (anyApprox) html += `<div class="note">≈ 통합 이전 기준 통계라 광주·전남 값을 인구로 가중평균한 근삿값입니다.</div>`;
    html += `</div>`;
    const chips = regs.map(r => [r, pop?.sigungu?.[D.keys[r]] ?? 0]).sort((a, b) => b[1] - a[1])
      .map(([r, p]) => `<button data-reg="${r}"><b>${regName[r]}</b>${man(p)}</button>`).join("");
    html += `<div class="sec"><h5>${s === UNI ? "구·시·군" : METRO.has(s) ? "구·군" : "시·군"}</h5><div class="chips">${chips}</div></div>`;
    html += landSec(a);
  } else {
    const r = sel.reg, s = regSido[r]; key = D.keys[r]; list = regHex[r];
    const a = aggHex(list), P0 = pop?.sigungu?.[key] ?? a.pop;
    const typ = /구$/.test(regName[r]) ? "자치구" : /군$/.test(regName[r]) ? "군" : "시";
    if ((METRO.has(s) || s === UNI) && s !== "세종") crumb = `<button class="crumb" data-sido="${s}">‹ ${SIDO_FULL[s]} 전체</button>`;
    html += `${crumb}<h3>${s === "세종" ? "세종특별자치시" : regName[r]}</h3><div class="sub">${SIDO_FULL[s]} · ${s === "세종" ? "특별자치시" : typ}</div>`;
    // 개별 시군구 패널은 국토 → 주민 → 정부·재정 순서로 핵심 정보를 먼저 보여준다.
    html += landSec(a);
    html += `<div class="sec"><h5>주민</h5>${row("인구", yr, fmtInt(P0) + "명", share(P0))}${row("인구밀도", "", fmtInt(P0 / (D.areas[key] || a.km2)) + "명/km²")}`;
    { const pc = statValue("popchg", key); if (pc != null) html += row("인구 증감률", findInd("natural_inc")?.yearSigungu, fmtStat("popchg", pc), rankOf("popchg", key), layer === "popchg"); }
    html += `</div>`;
    html += catSecs(key, layer);
  }
  if (selHex >= 0) html += hexSec(selHex);
  html += `<div class="note">인구: 국가데이터처 주민등록연앙인구(${yr}) · 통계는 [연감]에 출처가 있습니다.</div>`;
  body.innerHTML = html;
  body.scrollTop = 0;
  P.hidden = false; P.classList.remove("min"); $("app").classList.add("pop");
  body.querySelectorAll("[data-reg]").forEach(b => b.onclick = () => selectReg(+b.dataset.reg, -1, true));
  body.querySelectorAll("[data-sido]").forEach(b => b.onclick = () => selectSido(b.dataset.sido, true));
  function share(p) { const tot = Object.entries(pop?.sido || {}).filter(([k]) => k !== UNI).reduce((a, [, b]) => a + b, 0); return tot ? `전국의 ${(p / tot * 100).toFixed(1)}%` : ""; }
}
// 시군구 패널: 주제(테마)별로 그 시군구에 값이 있는 지표를 전부 보여준다. 값 없는 지표는 숨긴다.
function catSecs(key, layer) {
  let h = "";
  const themes = [...(D.stats?.themes || [])].sort((a, b) => {
    const priority = t => /정부|재정/.test((t.name || "") + " " + (t.id || "")) ? 0 : 1;
    return priority(a) - priority(b);
  });
  for (const t of themes) {
    if (t.id === "qol") continue;
    const rows = t.indicators.filter(i => statValue(i.id, key) != null);
    if (!rows.length) continue;
    h += `<div class="sec"><h5>${t.name}</h5>` + rows.map(i => row(i.name, i.yearSigungu, fmtStat(i.id, statValue(i.id, key)), rankOf(i.id, key), i.id === layer)).join("") + `</div>`;
  }
  return h;
}
function row(name, year, val, extra = "", hl = false) {
  return `<div class="row${hl ? " hl" : ""}"><span>${name}${year ? `<small>${year}</small>` : ""}</span><b>${val}${extra ? `<small>${extra}</small>` : ""}</b></div>`;
}
function landSec(a) {
  let h = `<div class="sec"><h5>국토 · ${fmtInt(a.n)}헥스 (약 ${fmtInt(a.km2)}km²)</h5>`;
  h += lcBlock(a);
  if (a.elev != null) h += row("평균 고도", "", fmtInt(a.elev) + "m") + row("가장 높은 칸", "", fmtInt(a.max) + "m");
  if (a.temp != null) h += row("연평균 기온", "평년", a.temp.toFixed(1) + "°C");
  if (a.prec != null) h += row("연강수량", "평년", fmtInt(a.prec) + "mm");
  return h + "</div>";
}
function hexSec(i) {
  const A = D.meta.hexAreaKm2, t = T_NAME[terrain[i]] || "–";
  const lc = D.lc ? D.lc[i].map((v, j) => [v, LC_NAMES[j]]).filter(x => x[0] >= 10).sort((a, b) => b[0] - a[0]).map(x => `${x[1]} ${x[0]}%`).join(" · ") : "";
  return `<div class="sec"><h5>누른 칸 (${D.q[i]}, ${D.r[i]})</h5><div class="hexinfo"><b>${t}</b>${D.elev ? ` · 평균 ${fmtInt(D.elev.mean[i])}m, 최고 ${fmtInt(D.elev.max[i])}m` : ""}<br>
    ${lc ? lc + "<br>" : ""}추정 인구 <b>${fmtInt(D.pop[i])}명</b> (${fmtInt(D.pop[i] / A)}명/km²)
    ${D.temp && D.temp[i] != null ? `<br>연평균 ${D.temp[i].toFixed(1)}°C · 연강수 ${fmtInt(D.prec[i])}mm` : ""}</div></div>`;
}

/* ── 탭·범례 ── */
/* ── 지표 선택: 상단 드롭다운(카테고리별, 데이터 유무 표시) ── */
const DATA_LAYERS = new Set(["terrain", "density", "elev", "lc", "temp", "prec", "popchg"]);
const LAYER_NAME = {terrain: "지형", density: "인구밀도", elev: "고도", lc: "토지피복", temp: "기온", prec: "강수량", popchg: "인구 증감"};
const layerName = id => LAYER_NAME[id] || findInd(id)?.name || TABS.find(t => t.id === id)?.name || id;
function hasData(id) {
  if (DATA_LAYERS.has(id)) return true;
  const n = Object.keys(D.stats?.values?.[id] || {}).length;
  const s = Object.keys(D.stats?.sidoValues?.[id] || {}).length;
  return n > 10 || s >= 10;
}
// 카테고리: 지형·기후 → 인구 → 통계 주제(테마) 순. 같은 지표는 한 번만 나온다.
function indGroups() {
  const used = new Set(), groups = [];
  const add = (name, ids, unitOf) => {
    const items = [];
    for (const id of ids) {
      if (used.has(id)) continue;
      used.add(id);
      if (layerColors(id) === null) continue;
      items.push({id, name: layerName(id), unit: unitOf?.(id) || "", ok: hasData(id)});
    }
    if (!items.length) return;
    const g = groups.find(x => x.name === name);   // 같은 주제는 한 그룹으로 합친다
    if (g) g.items.push(...items); else groups.push({name, items});
  };
  add("지형·기후", ["terrain", "elev", "lc", "temp", "prec"]);
  add("일기예보", ["fcst_temp", "fcst_rainp", "fcst_prec", "fcst_cloud", "fcst_wind", "fcst_uv", "fcst_pm25"]);
  add("인구", ["density", "popchg"]);   // 지도 레이어(인구밀도·인구 증감)도 통계 주제 '인구'에 합친다
  for (const t of (D.stats?.themes || [])) {
    const unit = id => t.indicators.find(i => i.id === id)?.unit || "";
    add(t.name, t.indicators.map(i => i.id), unit);
  }
  add("기타", TABS.map(t => t.id));
  return groups;
}
// PC(721px 이상)에서는 지표 목록을 항상 펼쳐 둔다. 모바일은 버튼을 눌렀을 때만 연다.
const PC = matchMedia("(min-width:721px)");
function renderTabs() {
  $("indCur").textContent = layerName(layer);
  syncZplay();
  if (!$("indMenu").hidden || PC.matches) openIndMenu(true);
}
// 드롭다운 한 줄: [초록 점][▶ 재생(시계열 있을 때)][이름 · 단위]
function indItem(i) {
  const s = D.stats?.series?.[i.id], can = !!s && s.p.length > 1;
  const on = i.id === layer ? " on" : "";
  return `<div class="im${on}"><i class="dot ${i.ok ? "ok" : "no"}" data-info="${i.id}"></i>`
    + (can ? `<button class="pl" data-p="${i.id}" title="과거부터 재생" aria-label="${i.name} 과거부터 재생">▶</button>` : `<span class="pl off"></span>`)
    + `<button class="nm" data-l="${i.id}">${i.name}${i.unit ? `<small>${i.unit}</small>` : ""}</button></div>`;
}
let indClosedPC = false;   // PC: X로 닫으면 다시 열 때까지 숨김
function openIndMenu(open) {
  const m = $("indMenu"), btn = $("indBtn");
  open = PC.matches ? !indClosedPC : open;
  m.hidden = !open; btn.setAttribute("aria-expanded", String(open));
  if (!open) { TIP.hidden = true; return; }
  const groups = indGroups(), all = groups.flatMap(g => g.items), linked = all.filter(i => i.ok).length;
  m.innerHTML = `<div class="indkey"><span><i class="dot ok"></i>데이터 있음</span><span><i class="dot no"></i>자료 연계 대기</span><span><b class="pkey">▶</b>Play</span><span class="tot">총지표수 ${all.length}개 · 데이터 연계 ${linked}개</span><button class="ind-x" aria-label="지표 목록 닫기">✕</button></div>`
    + groups.map(g => `<h6>${g.name}</h6>` + g.items.map(i =>
      indItem(i)).join("")).join("");
  m.querySelector(".ind-x").onclick = e => { e.stopPropagation(); indClosedPC = true; openIndMenu(false); };
  m.querySelectorAll("[data-l]").forEach(b => b.onclick = () => { if (!PC.matches) openIndMenu(false); setLayer(b.dataset.l); });
  m.querySelectorAll("[data-p]").forEach(b => b.onclick = () => { if (!PC.matches) openIndMenu(false); playStart(b.dataset.p); });
  if (!PC.matches) { const on = m.querySelector(".on"); if (on) on.scrollIntoView({block: "nearest"}); }
}
/* ── 시계열 재생: 지표마다 자기 시점 목록을 따라 한 칸씩 넘긴다 ── */
function stopAnim() {
  if (!PLAY) return;
  cancelAnimationFrame(PLAY.raf); clearTimeout(PLAY.hold);
  PLAY.raf = 0; PLAY.hold = 0; TWEEN = null;
}
function endPlay() { stopAnim(); PLAY = null; $("play").hidden = true; }
function playShow() {
  if (!PLAY) { $("play").hidden = true; return; }
  const s = D.stats.series[PLAY.id];
  $("play").hidden = false;
  $("pRange").max = s.p.length - 1; $("pRange").value = PLAY.i;
  $("pLab").textContent = fmtPer(s.p[PLAY.i]);
  $("pTog").textContent = PLAY.timer ? "❚❚" : "▶";
  $("pTog").setAttribute("aria-label", PLAY.timer ? "일시정지" : "재생");
}
function playAt(i) {   // 수동 이동(슬라이더 등): 보간 없이 바로 그 시점으로
  if (!PLAY) return;
  stopAnim();
  PLAY.i = i; playShow(); renderLegend(); if (sel) renderPanel(); redraw();
}
const easeInOut = p => p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
// 한 칸 전진: 시점 값을 TWEEN_MS 동안 부드럽게 섞어 그린 뒤, HOLD_MS 쉬고 다음 칸
function playNext() {
  if (!PLAY) return;
  PLAY.hold = 0;
  if (PLAY.i >= PLAY.n - 1) { PLAY.timer = false; playShow(); return; }   // 마지막 시점에서 멈춤
  const from = PLAY.i, to = from + 1, t0 = performance.now();
  PLAY.i = to; playShow(); renderLegend(); if (sel) renderPanel();
  const step = now => {
    const p = Math.min(1, (now - t0) / TWEEN_MS);
    if (p < 1) { TWEEN = {id: PLAY.id, a: from, b: to, e: easeInOut(p)}; redraw(); PLAY.raf = requestAnimationFrame(step); return; }
    TWEEN = null; PLAY.raf = 0; redraw();
    PLAY.hold = setTimeout(playNext, HOLD_MS);
  };
  PLAY.raf = requestAnimationFrame(step);
}
function playPause() {
  if (!PLAY) return;
  if (PLAY.timer) { stopAnim(); PLAY.timer = false; playShow(); return; }
  if (PLAY.i >= PLAY.n - 1) playAt(0);   // 끝까지 갔으면 처음부터
  PLAY.timer = true; playShow();
  PLAY.hold = setTimeout(playNext, HOLD_MS);
}
function playStart(id) {
  const s = D.stats?.series?.[id];
  if (!s || s.p.length < 2) { toast("시계열 자료가 없습니다"); return; }
  endPlay();
  PLAY = {id, i: 0, n: s.p.length, timer: false, raf: 0, hold: 0};
  setLayer(id);
  playPause();
}
// 지도 우측 버튼 ▶: 현재 지표가 시계열이면 보이고, 지표 목록의 ▶와 같은 동작(과거부터 재생)
function syncZplay() { const s = D.stats?.series?.[layer], ok = !!(s && s.p.length > 1), b = $("zplay"); b.classList.toggle("off", !ok); b.title = ok ? "과거부터 재생" : "시계열 자료 없음"; }
$("zplay").onclick = () => playStart(layer);
$("pTog").onclick = () => playPause();
$("pRange").oninput = e => { if (!PLAY) return; if (PLAY.timer) playPause(); playAt(+e.target.value); };
$("pX").onclick = () => { endPlay(); renderLegend(); redraw(); };

/* ── 데이터 설명 말풍선: 초록 점에 올리면 출처·시점·단위·산출 공식 ── */
const TIP = document.createElement("div");
TIP.className = "indtip"; TIP.hidden = true; document.body.appendChild(TIP);
function indInfo(id) {
  const i = findInd(id); if (!i) return "";
  const s = D.stats?.series?.[id];
  const per = s && s.p.length > 1 ? `${fmtPer(s.p[0])} ~ ${fmtPer(s.p[s.p.length - 1])} (${s.p.length}개 시점)` : (i.yearSigungu || i.yearSido || "–");
  return `<b>${i.name}</b><dl><dt>통계 출처</dt><dd>${i.source || "–"}</dd>`
    + `<dt>기준 시점</dt><dd>${per}</dd><dt>단위</dt><dd>${i.unit || "–"}</dd>`
    + `<dt>산출 공식</dt><dd>${i.note || "–"}</dd></dl>`;
}
function showTip(el) {
  TIP.innerHTML = indInfo(el.dataset.info); TIP.hidden = false;
  const r = el.getBoundingClientRect(), w = TIP.offsetWidth, h = TIP.offsetHeight;
  let x = r.right + 10, y = r.top + r.height / 2 - h / 2;
  if (x + w > innerWidth - 8) x = Math.max(8, r.left - w - 10);
  y = Math.min(Math.max(8, y), innerHeight - h - 8);
  TIP.style.left = x + "px"; TIP.style.top = y + "px";
}
let lastPT = "mouse";
const dotOf = e => e.target.closest?.(".dot[data-info]");
$("indMenu").addEventListener("pointerdown", e => { lastPT = e.pointerType; });
$("indMenu").addEventListener("pointerover", e => { const d = dotOf(e); if (d && e.pointerType === "mouse") showTip(d); });
$("indMenu").addEventListener("pointerout", e => { const d = dotOf(e); if (d && e.pointerType === "mouse" && !d.contains(e.relatedTarget)) TIP.hidden = true; });
$("indMenu").addEventListener("click", e => {   // 터치: 점을 탭하면 열고 닫는다
  const d = dotOf(e); if (!d) return;
  e.stopPropagation();
  if (lastPT !== "touch") return;
  if (!TIP.hidden && TIP.dataset.for === d.dataset.info) TIP.hidden = true;
  else { TIP.dataset.for = d.dataset.info; showTip(d); }
});

$("indBtn").onclick = e => { e.stopPropagation(); if (!PC.matches) openIndMenu($("indMenu").hidden); else { indClosedPC = false; openIndMenu(true); } };
document.addEventListener("click", e => { if (!PC.matches && !$("indDd").contains(e.target)) openIndMenu(false); });
document.addEventListener("keydown", e => { if (e.key === "Escape" && !PC.matches) openIndMenu(false); });
PC.addEventListener("change", () => openIndMenu(PC.matches));
function setLayer(id) {
  if (PLAY && PLAY.id !== id) endPlay();
  layer = id; renderTabs(); renderLegend(); if (sel) renderPanel(); redraw(); setHash();
}
function renderLegend() {
  const L = layerColors(layer); if (!L) return;
  const g = L.leg;
  let h = `<h4>${g.title}<small>${g.sub || ""}</small></h4>`;
  if (g.grad) h += `<div class="bar" style="background:${gradCSS(g.grad)}"></div><div class="ticks">${g.ticks.map(t => `<span>${t}</span>`).join("")}</div>`;
  if (g.sw) h += `<div class="sw">${g.sw.map(([c, n]) => `<span><i style="background:${c}"></i>${n}</span>`).join("")}</div>`;
  if (g.na) h += `<div class="sw" style="margin-top:4px"><span><i style="background:#46505e"></i>자료 없음</span></div>`;
  const lg = $("legend");
  lg.innerHTML = h;
  // 지표가 바뀔 때마다 범례를 왼쪽에서 오른쪽으로 닦아내며 보여준다
  // 재생 중에는 매 시점마다 범례가 움직이지 않게 닦아내기를 건너뛴다
  if (!PLAY) { lg.classList.remove("wipe"); void lg.offsetWidth; lg.classList.add("wipe"); } else lg.classList.remove("wipe");
}
$("legend").onclick = () => $("legend").classList.toggle("mini");
/* ── 연감 ── */
function renderBook() {
  const n = N.toLocaleString("ko-KR");
  const s = D.stats;
  const rows = [
    ["지형(고도)", "AWS Terrain Tiles (Mapzen terrarium, SRTM 등 합성)", "–", "m", "z10 타일 화소(약 150m)를 헥스별 평균·최고·표준편차로 집계", "https://registry.opendata.aws/terrain-tiles/"],
    ["토지피복", "ESA WorldCover 10m v200", "2021", "%", "약 100m로 줄여 칸 안 숲·농경지·시가지·초지·수역 비율 계산", "https://esa-worldcover.org/"],
    ["기온·강수량", "WorldClim 2.1 월별 평년값", "1970–2000", "°C·mm", "헥스 중심 값. 최근 기후보다 0.5~1°C 낮을 수 있음", "https://www.worldclim.org/data/worldclim21.html"],
    ["인구 분포", "WorldPop R2025A 1km 격자 + 시군구 주민등록인구로 보정", (D.meta.popYear || 2025) + "년 격자 → " + (s?.population?.year || "") + "년 시군구", "명", "격자 분포를 시군구 인구 합계에 맞춰 나눈 추정치", "https://www.worldpop.org/"],
    ["하천", "OpenStreetMap 기여자", "–", "–", "주요 하천 38개 이름 기준", "https://www.openstreetmap.org/copyright"],
    ["행정경계", "통계청 2018 시군구 경계 (southkorea-maps)", "2018", "–", "일반구는 시로 합침, 군위군은 대구로 옮김, 광주·전남은 전남광주통합특별시(2026.7.1)로 묶음", "https://github.com/southkorea/southkorea-maps"],
  ];
  let h = `<p class="lead">이 지도의 지형·수치는 공개 데이터에서 다시 계산했습니다. 헥스 하나는 폭 ${D.meta.hexWidthKm}km, 넓이 약 ${D.meta.hexAreaKm2}km²이며 대한민국 영토는 ${n}개 헥스입니다. 바다 쪽 칸은 땅이 절반 이상일 때만 넣었고, 작은 섬은 한 칸씩 살렸습니다(독도 포함).</p>`;
  h += `<div class="warn"><b>⚠ 참고용 개인 프로젝트</b><br>통계는 국가데이터처(KOSIS) 공개자료를 「클사무관의 라이프 인덱스」 수집 파이프라인으로 받은 것이고, 지형·인구 분포는 위성·격자 자료를 헥스로 옮긴 추정치입니다. 해석은 가능성의 범위로 봐 주시고, 어떤 기관의 공식 입장도 아닙니다.</div>`;
  h += `<div class="bk"><h3>지형·환경</h3><table class="src"><tr><th>지표</th><th>자료</th><th>시점</th><th>단위</th></tr>${rows.map(r => `<tr><td>${r[0]}</td><td><a href="${r[5]}" target="_blank" rel="noopener">${r[1]}</a><small>${r[4]}</small></td><td>${r[2]}</td><td>${r[3]}</td></tr>`).join("")}</table>`;
  if (s) {
    h += `<h3>통계 (국가데이터처 KOSIS · ${s.updated || ""} 수집)</h3><table class="src"><tr><th>지표</th><th>통계</th><th>시점</th><th>단위</th></tr>`;
    const pc = findInd("popchg");
    h += `<tr><td>${pc.name}</td><td>${pc.source}<small>${pc.note}</small></td><td>${pc.yearSigungu}</td><td>${pc.unit}</td></tr>`;
    for (const t of s.themes) for (const i of t.indicators) {
      if (Object.keys(s.values[i.id] || {}).length < 10) continue;
      h += `<tr><td>${i.name}</td><td>${i.source || ""}${i.note ? `<small>${i.note}</small>` : ""}</td><td>${i.yearSigungu || ""}</td><td>${i.unit || ""}</td></tr>`;
    }
    h += `</table>`;
  }
  h += `</div><div class="credit"><a href="https://github.com/lloydknam" target="_blank" rel="noopener"><img src="../assets/brand/lockup-dark.svg" alt="Lloyd's Balcony Lab · with claude · GitHub(@lloydknam)"></a>
    <span class="muted"><a style="color:var(--gold2)" href="../">← 클사무관의 라이프 인덱스</a> · 데이터 빌드 ${D.meta.built} · <a style="color:var(--gold2)" href="https://github.com/lloydknam/life-stats/tree/main/hexmap" target="_blank" rel="noopener">소스 코드</a></span></div>`;
  $("bookBody").innerHTML = h;
}

/* ── 검색 ── */
let qItems = [];
function buildSearch() {
  qItems = Object.keys(SIDO_FULL).map(s => ({t: SIDO_FULL[s], kw: s === UNI ? "광주전남광주광역시전라남도" : "", s: s, kind: "sido", pop: sidoPop(s) || 0}))
    .concat(D.keys.map((k, r) => ({t: regName[r] === "세종" ? "세종시" : regName[r], s: SIDO_FULL[regSido[r]], kind: "reg", r, pop: D.stats?.population?.sigungu?.[k] || 0})));
  const inp = $("q"), ul = $("qres"); let cur = [], on = 0;
  const pick = it => { ul.hidden = true; inp.value = ""; inp.blur(); it.kind === "sido" ? selectSido(it.s, true) : selectReg(it.r, -1, true); };
  inp.addEventListener("input", () => {
    const v = inp.value.trim().replace(/\s/g, "");
    if (!v) { ul.hidden = true; return; }
    cur = qItems.filter(it => (it.t + it.s + (it.kw || "")).replace(/\s/g, "").includes(v)).sort((a, b) => (b.t.startsWith(v) - a.t.startsWith(v)) || b.pop - a.pop).slice(0, 12);
    on = 0;
    ul.innerHTML = cur.map((it, j) => `<li data-j="${j}" class="${j === 0 ? "on" : ""}">${it.t}<span>${it.kind === "reg" ? it.s : "시·도"} · ${man(it.pop)}</span></li>`).join("") || `<li>검색 결과 없음</li>`;
    ul.hidden = false;
    ul.querySelectorAll("[data-j]").forEach(li => li.onpointerdown = e => { e.preventDefault(); pick(cur[+li.dataset.j]); });
  });
  inp.addEventListener("keydown", e => {
    if (e.key === "Enter" && cur[on]) pick(cur[on]);
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { on = (on + (e.key === "ArrowDown" ? 1 : -1) + cur.length) % cur.length; ul.querySelectorAll("li").forEach((li, j) => li.classList.toggle("on", j === on)); e.preventDefault(); }
    if (e.key === "Escape") { ul.hidden = true; inp.blur(); }
  });
  inp.addEventListener("blur", () => setTimeout(() => ul.hidden = true, 150));
}

/* ── 주소(#) 상태 ── */
function setHash() {
  const p = new URLSearchParams();
  if (layer !== "terrain") p.set("l", layer);
  if (sel?.type === "reg") p.set("r", D.keys[sel.reg]); else if (sel?.type === "sido") p.set("s", sel.sido);
  const h = p.toString(); history.replaceState(null, "", h ? "#" + h : location.pathname + location.search);
}
function readHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  const l = p.get("l"); if (l && (TABS.some(t => t.id === l) || findInd(l))) layer = l;
  const r = p.get("r"), s = MERGE[p.get("s")] || p.get("s");
  if (r && D.keys.includes(r)) setTimeout(() => selectReg(D.keys.indexOf(r), -1, true), 300);
  else if (s && SIDO_FULL[s]) setTimeout(() => selectSido(s, true), 300);
}

/* ── 모달 ── */
document.querySelectorAll(".modal,.sheet").forEach(m => m.addEventListener("click", e => { if (e.target === m || e.target.closest("[data-close]")) m.hidden = true; }));
$("btnBook").onclick = () => { renderBook(); $("mBook").hidden = false; };
$("btnHelp").onclick = $("btnHelp2").onclick = () => { $("helpN").textContent = N.toLocaleString("ko-KR"); $("mHelp").hidden = false; };
document.addEventListener("keydown", e => { if (e.key === "Escape") document.querySelectorAll(".modal,.sheet").forEach(m => m.hidden = true); });

/* ── 시작 ── */
(async () => {
  try { await load(); } catch (e) { $("loading").querySelector("p").textContent = "데이터를 불러오지 못했습니다: " + e.message; return; }
  const totPop = Object.entries(D.stats?.population?.sido || {}).filter(([k]) => k !== UNI).reduce((a, [, b]) => a + b, 0) || D.pop.reduce((a, b) => a + b, 0);
  $("chipPop").querySelector("b").textContent = man(totPop) + "명";
  $("chipHex").querySelector("b").textContent = indGroups().flatMap(g => g.items).filter(i => i.ok).length + "개";
  resize(); fitAll(); readHash(); renderTabs(); renderLegend(); buildSearch();
  window.addEventListener("resize", () => { const c = {...view}; resize(); Object.assign(view, c); redraw(); });
  $("loading").style.opacity = 0; setTimeout(() => $("loading").remove(), 400);
  if (!D.meta.has.elev) toast("지형 데이터를 준비 중이라 일부 레이어가 비어 있습니다");
})();
})();
