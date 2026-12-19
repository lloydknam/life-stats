"""KOSIS OpenAPI 수집기: scripts/indicators.json → data/data.json (광역·기초 분리).

사용:  KOSIS_API_KEY=키 python scripts/fetch_kosis.py

표마다 지역 코드 체계가 달라(통계청 11010 / 행안부 11110 / 국세청 A0101) 코드가 아니라
(시도 약칭, 지역명)으로 지역을 식별한다. 시 아래 일반구는 제외해 시·군·구 기준으로 맞춘다.

지표 필드(indicators.json):
  id, name, unit, higherIsBetter, source, note
  orgId, tblId, itmId(없으면 ALL), objL1~objL4, prdSe(없으면 Y→H→Q→M 순 시도), newEstPrdCnt
    objLn 값에 {"resolve": {"obj": "A", "name": "자살"}} 를 쓰면 메타에서 항목 코드를 찾아 넣는다
  regionDim: 지역 분류의 순번(기본 1) → 응답의 C{n}, C{n}_NM
  sidoCodeLen / sigunguCodeLen: 지역 코드 길이(기본 2 / 5, 없으면 0). sidoExtraLens: 시도 코드가 다른 길이로 섞인 표(예: [4])
  filters / exclude: 응답 행 필터. 값 "re:정규식", "~부분문자열", 그 외는 일치
  ratio: {"num": {...질의 덮어쓰기...}, "den": {...}, "scale": 100}  → 지역별 num/den*scale
  shareOf: {"dim": 3, "numRegex": "...", "totalName": "계", "scale": 100} → 분류 n의 이름이 정규식에 맞는 합 ÷ 총계
  sidoDim: 1 (+ regionDim: 2) → 시도가 별도 분류인 표. 시군구 분류의 '계'(totalName) 행이 시도 값
  meanOf: {"min": 6} → 지역별로 받은 행(분류 n개)의 단순 평균 (예: 지역안전등급 6개 분야)
  perPop: {"scale": 1000}  → 지역별 값 ÷ 주민등록인구(DT_1B040M5_1 총계) × scale  (표가 서로 달라도 (시도,지역명)으로 맞춘다)
"""
import json, os, re, sys, time, datetime, pathlib, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "scripts" / "indicators.json").read_text(encoding="utf-8"))
# 분할 실행: SHARD_INDEX/SHARD_COUNT가 있으면 지표 일부만 받아 data/parts/partN.json에 쓰고,
# SHARD_MERGE=1 이면 parts를 모아 data/data.json을 만든다.
SHARD_I = int(os.environ.get("SHARD_INDEX", "-1"))
SHARD_N = int(os.environ.get("SHARD_COUNT", "1"))
MERGE = os.environ.get("SHARD_MERGE") == "1"
# 샤드 시간 예산(분): 초과하면 남은 지표는 이번 실행에서 건너뛰고 이전 값을 유지한다.
# 워크플로 제한 시간에 걸려 병합이 통째로 실패하는 것을 막기 위함.
SHARD_BUDGET_S = int(os.environ.get("SHARD_BUDGET_MIN", "0") or 0) * 60
_T0 = time.time()
KEY = os.environ.get("KOSIS_API_KEY") or sys.exit("KOSIS_API_KEY 환경변수가 필요합니다.")
HIST_N = int(os.environ.get("HIST_N", "300"))   # 최근 N개 시점: KOSIS가 가진 과거 전체를 받는다

SIDO_ORDER = ["서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원",
              "충북", "충남", "전북", "전남", "경북", "경남", "제주"]
SIDO_STAT = {"11": "서울", "21": "부산", "22": "대구", "23": "인천", "24": "광주", "25": "대전",
             "26": "울산", "29": "세종", "31": "경기", "32": "강원", "33": "충북", "34": "충남",
             "35": "전북", "36": "전남", "37": "경북", "38": "경남", "39": "제주"}
SHORT = [("서울", "서울"), ("부산", "부산"), ("대구", "대구"), ("인천", "인천"), ("광주", "광주"),
         ("대전", "대전"), ("울산", "울산"), ("세종", "세종"), ("경기", "경기"), ("강원", "강원"),
         ("충청북", "충북"), ("충북", "충북"), ("충청남", "충남"), ("충남", "충남"),
         ("전라북", "전북"), ("전북", "전북"), ("전라남", "전남"), ("전남", "전남"),
         ("경상북", "경북"), ("경북", "경북"), ("경상남", "경남"), ("경남", "경남"), ("제주", "제주")]
DATA_URL = "https://kosis.kr/openapi/Param/statisticsParameterData.do"
META_URL = "https://kosis.kr/openapi/statisticsData.do"


GJ_GU = {"동구", "서구", "남구", "북구", "광산구"}   # 옛 광주광역시 자치구


def short_sido(name):
    n = (name or "").replace(" ", "")
    # 2026-07-01 출범한 전남광주통합특별시: 통합 이후 표는 이 이름(또는 새 코드)으로 나온다
    if "전남광주" in n or "광주전남" in n or "전라남도광주" in n:
        return "전남광주"
    for k, v in SHORT:
        if n.startswith(k):
            return v
    return None


def http(url):
    err = ""
    for a in range(3):
        try:
            with urllib.request.urlopen(url, timeout=90) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            err = str(e)
            time.sleep(2 * (a + 1))
    return {"err": "exc", "errMsg": err}


def resolve(ind, spec):
    q = urllib.parse.urlencode({"method": "getMeta", "apiKey": KEY, "format": "json", "jsonVD": "Y",
                                "type": "ITM", "orgId": ind["orgId"], "tblId": ind["tblId"]})
    rows = http(META_URL + "?" + q)
    if isinstance(rows, list):
        for r in rows:
            if r.get("OBJ_ID") == spec["obj"] and spec["name"] in (r.get("ITM_NM") or ""):
                return r["ITM_ID"]
    return None


def query(ind, over=None):
    """질의 1회. prdSe 가 틀리면 Y→H→Q→M 순으로 재시도."""
    cfg = {**ind, **(over or {})}
    q = {"method": "getList", "apiKey": KEY, "format": "json", "jsonVD": "Y",
         "orgId": cfg["orgId"], "tblId": cfg["tblId"], "itmId": cfg.get("itmId", "ALL"),
         "newEstPrdCnt": cfg.get("newEstPrdCnt", HIST_N)}
    for i in range(1, 5):
        v = cfg.get(f"objL{i}")
        if v is None:
            if i == 1:
                v = "ALL"
            else:
                continue
        if isinstance(v, dict):
            code = resolve(cfg, v["resolve"])
            if code is None:
                return {"err": "resolve", "errMsg": f"항목 코드 못 찾음: {v}"}
            v = code
        q[f"objL{i}"] = v
    order = [cfg["prdSe"]] if cfg.get("prdSe") else ["Y", "H", "Q", "M", "F", "IR"]
    last = None
    for pd in order:
        q["prdSe"] = pd
        rows = http(DATA_URL + "?" + urllib.parse.urlencode(q))
        if isinstance(rows, list):
            return rows
        last = rows
    if q["newEstPrdCnt"] > 1:   # 과거 전체 질의가 실패하면 최신 1시점으로라도 받는다
        FALLBACK.append(ind["id"])
        return query(ind, {**(over or {}), "newEstPrdCnt": 1})
    return last


def match(row, spec):
    for k, cond in (spec or {}).items():
        v = str(row.get(k, ""))
        if cond.startswith("re:"):
            if not re.search(cond[3:], v):
                return False
        elif cond.startswith("~"):
            if cond[1:] not in v:
                return False
        elif v != cond:
            return False
    return True


def num(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return None


SHARE_LOG = []
FALLBACK = []   # 과거 전체 질의가 실패해 최신 1시점으로 내려간 지표


def prepare(ind):
    """질의·가공을 거쳐 (code, name, DT, period, unit) 행 목록을 만든다."""
    rd = ind.get("regionDim", 1)
    cf, nf = f"C{rd}", f"C{rd}_NM"
    if "ratio" in ind:
        rt = ind["ratio"]
        a, b = query(ind, rt["num"]), query(ind, rt["den"])
        for x in (a, b):
            if isinstance(x, dict):
                return x
        den = {(r.get("PRD_DE"), r[cf]): num(r.get("DT")) for r in b if match(r, ind.get("filters"))}
        out = []
        for r in a:
            if not match(r, ind.get("filters")):
                continue
            n, d = num(r.get("DT")), den.get((r.get("PRD_DE"), r[cf]))
            if n is None and rt.get("nullAsZero") and d:
                n = 0.0  # KOSIS의 '-'(해당 없음)를 0으로 본다
            if n is None or not d:
                continue
            out.append({"code": r[cf], "name": r.get(nf, ""), "v": n / d * rt.get("scale", 1),
                        "per": r.get("PRD_DE"), "unit": "", "n": n, "d": d, "scale": rt.get("scale", 1)})
        return out
    rows = query(ind)
    if isinstance(rows, dict):
        return rows
    if "meanOf" in ind:   # 분류 여러 개(예: 분야별 등급)의 단순 평균
        agg = {}
        for r in rows:
            if not match(r, ind.get("filters")):
                continue
            v = num(r.get("DT"))
            if v is None:
                continue
            g = agg.setdefault((r.get("PRD_DE"), r[cf]), {"name": r.get(nf, ""), "s": 0.0, "k": 0, "per": r.get("PRD_DE")})
            g["s"] += v; g["k"] += 1
        need = ind["meanOf"].get("min", 1)
        return [{"code": c[1], "name": g["name"], "v": g["s"] / g["k"], "per": g["per"], "unit": ""}
                for c, g in agg.items() if g["k"] >= need]
    if "shareOf" in ind:
        so = ind["shareOf"]
        d = f"C{so['dim']}_NM"
        rx = re.compile(so["numRegex"])
        agg = {}
        for r in rows:
            if not match(r, ind.get("filters")):
                continue
            v = num(r.get("DT"))
            if v is None:
                continue
            g = agg.setdefault((r.get("PRD_DE"), r[cf]), {"name": r.get(nf, ""), "lab": {}, "t": None, "per": r.get("PRD_DE")})
            nm = (r.get(d) or "").strip()
            if nm == so.get("totalName", "계"):
                g["t"] = v
            elif rx.search(nm):
                g["lab"][nm] = v
        # 연령 구간이 겹치면(예: '65 - 69세'와 '65세 이상'이 함께 있음) 이중 합산되므로
        # 겹치지 않는 구간만 고른다: 좁은 구간 우선.
        def band(nm):
            t = nm.replace(" ", "")
            m = re.match(r"^(\d+)[-~](\d+)세", t)
            if m:
                return int(m.group(1)), int(m.group(2))
            m = re.match(r"^(\d+)세이상", t)
            if m:
                return int(m.group(1)), 999
            m = re.match(r"^(\d+)세$", t)
            if m:
                return int(m.group(1)), int(m.group(1))
            return None
        labs = set().union(*[g["lab"].keys() for g in agg.values()]) if agg else set()
        # 65세부터 빈틈없이 이어지는 가장 촘촘한 구간 사슬을 고른다
        bands = {nm: b for nm in labs if (b := band(nm))}
        chosen, cur = [], min((b[0] for b in bands.values()), default=0)
        while bands:
            nxt = sorted([(b[1] - b[0], nm) for nm, b in bands.items() if b[0] == cur])
            if not nxt:
                break
            nm = nxt[0][1]; chosen.append(nm)
            if bands[nm][1] >= 999:
                break
            cur = bands[nm][1] + 1
        if not bands:   # 연령 구간이 아닌 분류(산업 등)는 정규식에 맞는 항목을 모두 더한다
            chosen = sorted(labs)
        SHARE_LOG.append(f'  · {ind["id"]} 분자 구간 {sorted(chosen, key=lambda x: (band(x) or (0,))[0])} (제외 {sorted(labs - set(chosen))})')
        return [{"code": c[1], "name": g["name"], "v": sum(g["lab"].get(nm, 0) for nm in chosen) / g["t"] * so.get("scale", 100),
                 "per": g["per"], "unit": "%"} for c, g in agg.items() if g["t"]]
    out = []
    sdim = ind.get("sidoDim")   # 시도와 시군구가 서로 다른 분류에 있는 표(예: 미분양): 2자리 시도 + 3자리 순번 코드로 바꾼다
    sido_ix, gu_ix = {}, {}
    for r in rows:
        if not match(r, ind.get("filters")) or match(r, ind.get("exclude")) and ind.get("exclude"):
            continue
        v = num(r.get("DT"))
        if v is None:
            continue
        code, name = r.get(cf, ""), r.get(nf, "")
        if sdim:
            sc = r.get(f"C{sdim}")
            si = sido_ix.setdefault(sc, f"{len(sido_ix) + 1:02d}")
            if (name or "").strip() == ind.get("totalName", "계"):
                code, name = si, r.get(f"C{sdim}_NM", "")
            else:
                code = si + gu_ix.setdefault((sc, code), f"{len(gu_ix) + 1:03d}")
        out.append({"code": code, "name": name, "v": v,
                    "per": r.get("PRD_DE"), "unit": r.get("UNIT_NM") or ""})
    return out


def unify_code(c):
    """전남광주통합특별시 표(2026~)는 옛 광주·전남에 '12'를 붙인 코드를 쓴다: 1224=광주, 1236=전남, 1224010=광주 동구."""
    if c.isdigit() and len(c) in (4, 7) and c.startswith("12") and c[2:4] in ("24", "36"):
        return c[2:]
    return c


def meta_sido(ind, sl):
    """자료에는 시도 행이 없고 메타에만 있는 표(예: 부동산원 '10:서울'): 메타의 시도 코드 → 시도 약칭"""
    q = urllib.parse.urlencode({"method": "getMeta", "apiKey": KEY, "format": "json", "jsonVD": "Y",
                                "type": "ITM", "orgId": ind["orgId"], "tblId": ind["tblId"]})
    rows = http(META_URL + "?" + q)
    out = {}
    if isinstance(rows, list):
        for r in rows:
            c = str(r.get("ITM_ID", ""))
            if r.get("OBJ_ID_SN") in (ind.get("regionDim", 1), str(ind.get("regionDim", 1))) and len(c) == sl:
                s = short_sido(r.get("ITM_NM", ""))
                if s:
                    out[c] = s
    return out


def split_levels(rows, ind, canon_codes=None):
    rows = [{**r, "code": unify_code(str(r.get("code", "")))} for r in rows]
    sl, gl = ind.get("sidoCodeLen", 2), ind.get("sigunguCodeLen", 5)
    sidomap, sd = (meta_sido(ind, sl) if ind.get("sidoMeta") else {}), {}
    for r in rows:
        if sl and (len(r["code"]) == sl or len(r["code"]) in ind.get("sidoExtraLens", [])) and r["code"] != "0" * sl:
            s = short_sido(r["name"]) or SIDO_STAT.get(r["code"])
            if s:
                sidomap[r["code"]] = s
                sd[s] = r["v"]
    if ind.get("nameOnlyRegion"):
        for r in rows:
            s = short_sido(r.get("name", ""))
            if s and s != "전남광주":
                sd[s] = r["v"]
        return sd, {}, {}
    cand = [r for r in rows if gl and len(r["code"]) == gl and not r["code"].startswith("0" * gl)]
    codes = {r["code"] for r in cand}
    # 시 행이 없고 일반구만 있는 표: 기준 목록(canon)에 시가 있으면 구의 분자·분모를 합산해 시 값을 만든다
    kids, skip = {}, set()
    if gl == 5 and canon_codes:
        for r in cand:
            c = r["code"]
            par = c[:-1] + "0"
            if c.isdigit() and c[-1] != "0" and par not in codes and par in canon_codes and "n" in r:
                kids.setdefault(par, []).append(r)
                skip.add(c)
    sg, cmap = {}, {}
    for par, ks in kids.items():
        d = sum(k["d"] for k in ks)
        if d:
            sg[canon_codes[par]] = sum(k["n"] for k in ks) / d * ks[0]["scale"]
            cmap[canon_codes[par]] = par
    for r in cand:
        c = r["code"]
        if c in skip:
            continue
        # 일반구(시 아래 구) 제외: 통계청·행안부식 숫자 5자리 코드(시 31010 → 구 31011)에만 적용.
        # 4자리 순번형(1101…)·국세청식(A0101…)은 순번이라 이 규칙이 맞지 않는다.
        if gl == 5 and c.isdigit() and c[:-1] + "0" in codes and c[-1] != "0":
            continue
        sido = sidomap.get(c[:sl]) if sl else None
        sido = sido or SIDO_STAT.get(c[:2]) or short_sido(r["name"].split(" ")[0])
        if not sido:
            continue
        name = re.sub(r"(?<=\S)\s{2,}(?=\S)", "", r["name"].strip())   # '동  구' → '동구'
        parts = name.split(" ")
        if len(parts) > 1 and short_sido(parts[0]):
            name = " ".join(parts[1:])
        if short_sido(name) == "세종" and "세종" in name:
            name = "세종"
        if sido == "전남광주":   # 통합특별시 아래 시군구 → 기존 광주|구, 전남|시군 키로 이어 붙임
            sido = "광주" if name in GJ_GU else "전남"
        sg[(sido, name)] = r["v"]
        cmap[(sido, name)] = c
    return sd, sg, cmap


# 행정구역 개편으로 옛 이름이 남은 표: (옛 시도, 옛 이름) → 기준 키
RENAMED = {("경북", "군위군"): ("대구", "군위군"),      # 2023.7.1 대구 편입
           ("인천", "남구"): ("인천", "미추홀구"),      # 2018.7.1 명칭 변경
           ("경기", "여주군"): ("경기", "여주시"), ("충북", "청원군"): ("충북", "청주시"),
           ("경남", "통합창원시"): ("경남", "창원시"), ("인천", "미추홀구(남구)"): ("인천", "미추홀구"),
           ("부산", "진구"): ("부산", "부산진구")}            # 심평원 표는 부산진구를 '진구'로 적는다
GAP_LOG = []


def fill_gaps(ind, rows, sd, sg):
    """기준 목록(229)에 맞추며 빈칸을 메운다.
    ❶ 옛 이름 → 새 이름  ❷ 시 행 없이 일반구만 있는 표: 구 값을 합산(인구당 지표·비율 지표만)  ❸ 세종: 단층제라 시도 값 = 시군구 값.
    그래도 남는 빈칸과 기준 목록 밖 지역 이름을 보고서에 남긴다."""
    out = {k: v for k, v in sg.items() if k in CANON_KEYS}
    for k, v in sg.items():
        nk = RENAMED.get(k)
        if not nk and k not in CANON_KEYS and ind.get("fuzzyNames"):
            # 줄임 이름 표(심평원 '동대문'·'수원장안' 등): 접미사 시·군·구를 붙여 기준 목록에 하나만 맞으면 쓴다
            hit = [(k[0], k[1] + x) for x in ("구", "시", "군") if (k[0], k[1] + x) in CANON_KEYS]
            nk = hit[0] if len(hit) == 1 else None
        if nk and nk in CANON_KEYS and nk not in out:
            out[nk] = v
    # ❷ 일반구 합산: 이름이 '수원시 장안구'·'수원시장안구'이거나, 같은 표에 '장안구' 행만 있고 코드 앞자리가 시와 같은 경우
    summable = "perPop" in ind
    agg = {}
    for r in rows:
        if not summable and "n" not in r:
            break
        nm = re.sub(r"\s+", " ", (r.get("name") or "").strip())
        parts = nm.split(" ")
        if len(parts) > 1 and short_sido(parts[0]):
            parts = parts[1:]
        m = re.match(r"^(\S+?시)\s?(\S.*구)$", " ".join(parts))   # '고양시 일산 동구'처럼 구 이름에 띄어쓰기
        if not m:
            continue
        sido = short_sido(nm.split(" ")[0]) or SIDO_STAT.get(str(r.get("code", ""))[:2])
        cand = [k for k in CANON_KEYS if k[1] == m.group(1) and (sido is None or k[0] == sido)]
        if len(cand) != 1 or cand[0] in out:
            continue
        agg.setdefault(cand[0], {})[m.group(2).replace(" ", "")] = r   # 같은 구가 여러 행이면 split_levels처럼 마지막 행
    for k, kids in agg.items():
        ks = list(kids.values())
        if summable:
            out[k] = sum(x["v"] for x in ks)
        else:
            d = sum(x["d"] for x in ks)
            if not d:
                continue
            out[k] = sum(x["n"] for x in ks) / d * ks[0]["scale"]
        GAP_LOG.append(f'  · {ind["id"]} 일반구 {len(ks)}개 합산 → {k[0]}|{k[1]}')
    # ❹ 광역시 자치구 값이 없고 광역 단위로만 집계되는 지표(상수도 등): 시 값을 구에 쓴다
    if ind.get("fillFromSido"):
        for (a, b) in CANON_KEYS:
            if (a, b) not in out and a in ("서울", "부산", "대구", "인천", "광주", "대전", "울산") and b.endswith("구") and sd.get(a) is not None:
                out[(a, b)] = sd[a]
    # ❸ 세종
    if ("세종", "세종") in CANON_KEYS and ("세종", "세종") not in out and sd.get("세종") is not None:
        out[("세종", "세종")] = sd["세종"]
    miss = sorted(f"{a}|{b}" for (a, b) in CANON_KEYS if (a, b) not in out)
    if out and miss:
        extra = sorted(f"{a}|{b}" for (a, b) in sg if (a, b) not in CANON_KEYS and RENAMED.get((a, b)) not in out)
        GAP_LOG.append(f'  · {ind["id"]} 빈칸 {len(miss)}: {miss[:20]} / 기준 밖 {len(extra)}: {extra[:20]}')
    return out


def latest_only(rows):
    if not isinstance(rows, list):
        return rows
    m = max((r["per"] for r in rows if r.get("per")), default=None)
    return [r for r in rows if r.get("per") == m]


def group_by_per(rows):
    g = {}
    for r in rows:
        g.setdefault(r.get("per"), []).append(r)
    return g


# 기준 시·군·구 목록(229): 합계출산율 표의 최신 시점에서 가져온다. 다른 표는 이 목록에 있는 지역만 사용.
_bi = next(i for t in CFG["themes"] for i in t["indicators"] if i["id"] == "birth")
_rows = latest_only(prepare(_bi))
CANON_CODES, CANON_KEYS = {}, set()
if isinstance(_rows, list):
    _sd, _sg, _cm = split_levels(_rows, _bi)
    CANON_KEYS = set(_sg.keys())
    CANON_CODES = {c: k for k, c in _cm.items()}

# 인구(분모) — 시점별 주민등록연앙인구 총계. perPop 지표는 같은 시점의 인구로 나눈다.
POP_BY = {}
_ag = next(i for t in CFG["themes"] for i in t["indicators"] if i["id"] == "aging")
_pi = {k: v for k, v in _ag.items() if k != "shareOf"}
_pi["filters"] = {"C3_NM": "계"}
_prow = prepare(_pi)
if isinstance(_prow, list):
    for p_, rs in group_by_per(_prow).items():
        if not p_:
            continue
        psd, psg, _ = split_levels(rs, _pi, CANON_CODES)
        POP_BY[p_] = {"sd": psd, "sg": {k: v for k, v in psg.items() if k in CANON_KEYS}}
POP = POP_BY.get(max(POP_BY, default=None), {})

regions, rindex = [], {}
values, sido_values, themes, report = {}, {}, [], []
series = {}   # 지표 id → {"p": [시점…], "sg": {"시도|시군구": [값 또는 null…]}, "sd": {시도: [...]}}

_flat = -1
for theme in ([] if MERGE else CFG["themes"]):
    items = []
    for ind in theme["indicators"]:
        _flat += 1
        if SHARD_I >= 0 and _flat % SHARD_N != SHARD_I:
            continue
        if SHARD_BUDGET_S and time.time() - _T0 > SHARD_BUDGET_S:
            report.append(f'BUDGET {ind["id"]}: 시간 예산 초과로 이번 실행 건너뜀(이전 값 유지)')
            continue
        if ind.get("disabled"):
            report.append(f'SKIP {ind["id"]}: {ind.get("note", "검증 대기")}')
            continue
        rows = prepare(ind)
        if isinstance(rows, dict):
            report.append(f'SKIP {ind["id"]}: {rows.get("errMsg")}')
            continue
        if "perPop" in ind and not POP_BY:
            report.append(f'SKIP {ind["id"]}: 인구 분모 없음')
            continue
        raw, res = {}, {}
        for p_, rs in sorted(group_by_per(rows).items()):
            if not p_:
                continue
            sd, sg, _ = split_levels(rs, ind, CANON_CODES)
            if CANON_KEYS:
                sg = fill_gaps(ind, rs, sd, sg)
            raw[p_] = (rs, sg)
            if "perPop" in ind:
                pp = POP_BY.get(p_)
                if not pp:
                    continue
                k = ind["perPop"].get("scale", 1)
                sd = {a: v / pp["sd"][a] * k for a, v in sd.items() if pp["sd"].get(a)}
                sg = {a: v / pp["sg"][a] * k for a, v in sg.items() if pp["sg"].get(a)}
            if sd or sg:
                res[p_] = (sd, sg)
        if not res:
            report.append(f'EMPTY {ind["id"]}: rows={len(rows)} sample={[r["code"]+":"+r["name"] for r in rows[:3]]}')
            continue
        latest = max(res)
        if CANON_KEYS and latest in raw:
            lrs, lsg = raw[latest]
            lost = [f"{a}|{b}" for (a, b) in split_levels(lrs, ind, CANON_CODES)[1] if (a, b) not in CANON_KEYS and a in ("광주", "전남", "전남광주")]
            if lost:
                report.append(f'  · {ind["id"]} 기준목록 밖 광주·전남 {len(lost)}개: {lost[:6]}')
        sd_l, sg_l = res[latest]
        gv = {}
        for (sido, name), v in sg_l.items():
            key = f"{sido}|{name}"
            if key not in rindex:
                rindex[key] = True
                regions.append({"code": key, "sido": sido, "name": name})
            gv[key] = v
        values[ind["id"]] = gv
        sido_values[ind["id"]] = sd_l
        pers = sorted(res)
        sgs, sds = {}, {}
        for j, p_ in enumerate(pers):
            sd_p, sg_p = res[p_]
            for (sido, name), v in sg_p.items():
                sgs.setdefault(f"{sido}|{name}", [None] * len(pers))[j] = round(v, 4)
            for s_, v in sd_p.items():
                sds.setdefault(s_, [None] * len(pers))[j] = round(v, 4)
        series[ind["id"]] = {"p": pers, "sg": sgs, "sd": sds}
        unit = ind.get("unit") or next((r["unit"] for r in rows if r.get("unit")), "")
        items.append({"id": ind["id"], "name": ind["name"], "unit": unit,
                      "higherIsBetter": ind["higherIsBetter"], "source": ind.get("source", "KOSIS"),
                      "yearSido": latest if sd_l else None, "yearSigungu": latest if sg_l else None,
                      "from": pers[0], "to": pers[-1], "note": ind.get("note", "")})
        report.append(f'OK {ind["id"]}: 시도 {len(sd_l)}, 시군구 {len(sg_l)}, 최신 {latest}, 시점 {len(pers)}개 ({pers[0]}~{pers[-1]})')
        time.sleep(0.3)
    if items:
        themes.append({"id": theme["id"], "name": theme["name"], "indicators": items})

if MERGE:
    for _pf in sorted((ROOT / "data" / "parts").glob("part*.json")):
        _part = json.loads(_pf.read_text(encoding="utf-8"))
        for _t in _part["themes"]:
            _tgt = next((t for t in themes if t["id"] == _t["id"]), None)
            if _tgt is None:
                themes.append(_t)
            else:
                _tgt["indicators"].extend(_t["indicators"])
        values.update(_part["values"])
        sido_values.update(_part["sidoValues"])
        series.update(_part["series"])
        for _r in _part["regions"]:
            if _r["code"] not in rindex:
                rindex[_r["code"]] = True
                regions.append(_r)
        report.extend(_part["report"])
        SHARE_LOG.extend(_part["shareLog"])
        FALLBACK.extend(_part["fallback"])
        GAP_LOG.extend(_part["gapLog"])

# 지역 목록(시군구)에 없는 시계열 키는 뺀다
for s_ in series.values():
    s_["sg"] = {k: v for k, v in s_["sg"].items() if k in rindex}

pop_out = {}
if POP:
    pop_out = {"year": max(POP_BY),
               "sido": {k: round(v) for k, v in POP["sd"].items()},
               "sigungu": {f"{a}|{b}": round(v) for (a, b), v in POP["sg"].items()}}

# Preserve catalogue-only indicators added by the Life Map/Life Index.
# They remain visible until a verified KOSIS/API collector is configured.
old_path = ROOT / "data" / "data.json"
if old_path.exists() and SHARD_I < 0:
    try:
        old = json.loads(old_path.read_text(encoding="utf-8"))
        by_id = {i["id"] for t in themes for i in t["indicators"]}
        theme_by_id = {t["id"]: t for t in themes}
        for old_theme in old.get("themes", []):
            for ind in old_theme.get("indicators", []):
                iid = ind.get("id")
                if not iid or iid in by_id:
                    continue
                configured = next((x for th in CFG["themes"] for x in th["indicators"] if x.get("id") == iid), None)
                if configured and configured.get("disabled"):
                    values[iid] = {}
                    sido_values[iid] = {}
                    continue
                # 주제 배치는 설정(indicators.json)을 우선한다. 이전 data.json의 옛 주제 id로 되살리지 않는다.
                cfg_theme = next((th for th in CFG["themes"] for x in th["indicators"] if x.get("id") == iid), None)
                tid = cfg_theme["id"] if cfg_theme else old_theme["id"]
                tname = cfg_theme["name"] if cfg_theme else old_theme.get("name", old_theme["id"])
                target = theme_by_id.get(tid)
                if target is None:
                    target = {"id": tid, "name": tname, "indicators": []}
                    themes.append(target)
                    theme_by_id[tid] = target
                target["indicators"].append(ind)
                by_id.add(iid)
                values[iid] = old.get("values", {}).get(iid, {})
                sido_values[iid] = old.get("sidoValues", {}).get(iid, {})
                if iid in old.get("series", {}):
                    series[iid] = old["series"][iid]
    except (ValueError, OSError, KeyError):
        report.append("WARN: previous catalogue could not be preserved")

# 주제 순서는 설정 순서를 따른다 (이전 실행에서 남은 주제는 뒤로)
_order = {t["id"]: i for i, t in enumerate(CFG["themes"])}
themes.sort(key=lambda t: _order.get(t["id"], len(_order)))

if SHARD_I >= 0:
    (ROOT / "data" / "parts").mkdir(parents=True, exist_ok=True)
    _part = {"themes": themes, "values": values, "sidoValues": sido_values, "series": series,
             "regions": regions, "report": report, "shareLog": SHARE_LOG, "fallback": FALLBACK, "gapLog": GAP_LOG}
    (ROOT / "data" / "parts" / f"part{SHARD_I}.json").write_text(json.dumps(_part, ensure_ascii=False), encoding="utf-8")
    print("\n".join(report))
    print("shard", SHARD_I, "of", SHARD_N, "indicators", sum(len(t["indicators"]) for t in themes))
    sys.exit(0)

out = {"meta": {"isSample": False, "updated": datetime.date.today().isoformat(), "histN": HIST_N},
       "themes": themes, "sidos": SIDO_ORDER, "regions": regions,
       "values": values, "sidoValues": sido_values, "population": pop_out, "series": series}
(ROOT / "data").mkdir(exist_ok=True)
(ROOT / "data" / "data.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
report += [f"FALLBACK 최신 1시점만: {x}" for x in FALLBACK] + SHARE_LOG + ["", "[빈칸 점검]"] + GAP_LOG
(ROOT / "data" / "fetch_report.txt").write_text("\n".join(report), encoding="utf-8")
print("\n".join(report))
print("regions", len(regions), "indicators", len(values), "series", len(series))
