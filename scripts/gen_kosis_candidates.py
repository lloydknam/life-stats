"""KOSIS 시군구 카탈로그(미연결 표)에서 지표 설정 후보를 자동 생성한다.

- 표 구조(data/table_meta.json)로 시군구 축·항목(ITEM)·나머지 축의 '계' 코드를 정한다.
- 축이 애매하거나(합계 코드 없음, 항목 여러 개, 금액 단위) 표는 건너뛴다.
- 방향(높을수록 좋은지)은 키워드로 추정하되, 확실하지 않으면 기본값(높을수록 오른쪽)이고 note에 표시한다.
- 기존 지표(연결된 tblId, 이름 유사도 Jaccard ≥ 0.5)와 중복되는 표는 넣지 않는다.
- 결과는 scripts/indicators.json 의 주제(theme)에 id 'kx_' 접두사로 추가한다.
"""
import json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CFG_PATH = ROOT / "scripts" / "indicators.json"
cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
meta = json.loads((ROOT / "data" / "table_meta.json").read_text(encoding="utf-8"))
cat = json.loads((ROOT / "data" / "kosis_sigungu_tables.json").read_text(encoding="utf-8"))
tables = cat.get("tables", cat)

THEME_BY_PATH = {"인구": "pop", "복지": "welfare", "보건": "health", "노동": "labor", "소득": "income",
                 "경제": "economy", "기업": "economy", "산업": "economy", "주거": "housing",
                 "국토이용": "housing", "주택": "housing", "재정": "fiscal", "범죄": "safety",
                 "안전": "safety", "문화": "culture", "교육": "education", "교통": "transport",
                 "환경": "environment", "교통ㆍ물류": "transport", "범죄ㆍ안전": "safety"}
THEME_IDS = [t["id"] for t in cfg["themes"]]
THEME_NAME = {t["id"]: t["name"] for t in cfg["themes"]}
TOTAL_NAMES = {"계", "합계", "총계", "전체"}
REGION_RE = re.compile(r"시군구|시·군·구|시·군|행정구역|시군")
SKIP_RE = re.compile(r"세별|연령|성별|학년|졸업|각세|외국인|어린이집|산업별|직업별|종사상|혼인|이혼|코로나|COVID|영향도|미준수|유증상|방역")
NEG_RE = re.compile(r"사망|범죄|발생|신고|사고|부채|미분양|체납|실업|미준수|유증상|피해|자살|결핵|감염|이혼|사기|화재|분쟁|오염|위반|폐업|도산|파산")
COUNT_UNITS = {"명", "건", "개"}   # 가구·세대 등은 인구 분모와 맞지 않아 제외
PCT_UNITS = {"%", "퍼센트"}

# KOSIS 카탈로그의 첫 글자 경로(A/F/D…)는 분류 코드라서, 경로 전체의 키워드로 주제를 정한다(앞에서부터 첫 일치).
THEME_KW = [
    ("pop", "인구|주민등록|가구"),
    ("economy", "양도소득|소득세|세무|납세|국세|지방세|조세|폐업|창업|법인"),
    ("health", "보건|건강|의료|진료|요양기관|병원|의원|질병|사망|흡연|음주|감염|정신"),
    ("welfare", "복지|연금|장기요양|기초생활|노령|장애|보육|아동|수급"),
    ("labor", "노동|고용|사업체|임금|근로|취업"),
    ("economy", "경제|기업|산업|광업|제조|창업|법인|국세|지방세|조세|세무|납세|사업체수"),
    ("income", "소득"),
    ("housing", "주거|주택|주차|국토|지가|지적|건축|미분양|토지"),
    ("fiscal", "재정|예산|세외수입|징수|교부금"),
    ("safety", "범죄|안전|재난|화재|교통사고|자연재해|재해"),
    ("culture", "문화|여가|체육|관광|도서"),
    ("education", "교육|학교|학생|대학"),
    ("transport", "교통|자동차|물류|도로|운수"),
    ("environment", "환경|기상|대기|폐기물|수질|폐수|낙뢰|기후"),
]
def theme_of(path):
    for tid, kw in THEME_KW:
        if re.search(kw, path or ""):
            return tid
    return None

linked = {x.get("tblId") for t in cfg["themes"] for x in t["indicators"] if x.get("tblId")}
existing_names = [x.get("name", "") for t in cfg["themes"] for x in t["indicators"]]
existing_ids = {x["id"] for t in cfg["themes"] for x in t["indicators"]}

def tokens(s):
    s = re.sub(r"\[.*?\]|\(.*?\)", " ", s)
    s = re.sub(r"시군구별|시·군·구별|시도별|시도|시군구|시·군·구|현황|지역별|별", " ", s)
    return {w for w in re.split(r"[\s,·ㆍ/\-]+", s) if len(w) >= 2}

def jaccard(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0

existing_tok = [tokens(n) for n in existing_names]

def total_code(obj):
    for code_name in obj.get("sample", []):
        code, _, name = code_name.partition(":")
        if name.strip() in TOTAL_NAMES:
            return code
    return None

def unit_of(item_name):
    m = re.search(r"\[(.+?)\]\s*$", item_name)
    return m.group(1).strip() if m else ""

stats = {"skip_linked": 0, "skip_struct": 0, "skip_dup": 0, "skip_name": 0, "added": 0}
new_by_theme = {}
for t in tables:
    tid = t.get("TBL_ID")
    nm = t.get("TBL_NM", "")
    path = t.get("PATH", "")
    if tid in linked:
        stats["skip_linked"] += 1; continue
    if SKIP_RE.search(nm):
        stats["skip_name"] += 1; continue
    theme = theme_of(path)
    if theme not in THEME_IDS:
        stats["skip_struct"] += 1; continue
    m = meta.get(tid)
    if not m:
        stats["skip_struct"] += 1; continue
    objs = m["objs"]
    items = objs.get("ITEM")
    if not items or not items.get("sample"):
        stats["skip_struct"] += 1; continue
    # 항목은 단위가 명·가구·건 등 셀 수 있는 값이거나 %인 것 중 정확히 하나일 때만 쓴다(여럿이면 어느 것인지 모호)
    cands = []
    for s_ in items["sample"]:
        c_, _, n_ = s_.partition(":")
        u_ = unit_of(n_)
        if u_ in COUNT_UNITS | PCT_UNITS:
            cands.append((c_, n_, u_))
    if len(cands) != 1 or (items.get("n", 0) > len(items["sample"])):
        stats["skip_struct"] += 1; continue
    item_code, item_name, unit = cands[0]
    region_oid = None
    others = []
    for oid, o in objs.items():
        if oid == "ITEM":
            continue
        if region_oid is None and REGION_RE.search(o.get("OBJ_NM", "")):
            region_oid = oid
        else:
            others.append(oid)
    if region_oid is None or len(others) > 3:
        stats["skip_struct"] += 1; continue
    # 나머지 축: 각 축의 합계 코드가 있어야 한다 (없으면 건너뜀)
    codes = {}
    ok = True
    for oid in others:
        c = total_code(objs[oid])
        if c is None:
            ok = False; break
        codes[oid] = c
    if not ok:
        stats["skip_struct"] += 1; continue
    name_tok = tokens(nm)
    if any(jaccard(name_tok, et) >= 0.5 for et in existing_tok) or any(jaccard(name_tok, tokens(n)) >= 0.5 for n in [x.get('name','') for v in new_by_theme.values() for x in v]):
        stats["skip_dup"] += 1; continue
    # objL 순서: 표의 축 순서(ITEM 제외)를 따른다. 지역 축은 ALL.
    order = [oid for oid in objs if oid != "ITEM"]
    spec = {"id": f"kx_{tid.lower()}_{item_code.lower()}", "name": nm.strip(), "unit": "%" if unit in PCT_UNITS else "인구 천 명당" if unit in COUNT_UNITS else unit,
            "higherIsBetter": not NEG_RE.search(nm),
            "orgId": m["orgId"], "tblId": tid, "itmId": item_code, "source": "KOSIS 시군구 표 자동 연결",
            "note": "자동 생성 (검증 대기) · " + ("방향 기본값: 높을수록 오른쪽" if not NEG_RE.search(nm) else "방향: 키워드 추정(낮을수록 좋음)")}
    for i, oid in enumerate(order, start=1):
        if i > 4:
            break
        spec[f"objL{i}"] = "ALL" if oid == region_oid else codes[oid]
    if unit in COUNT_UNITS:
        spec["perPop"] = {"scale": 1000}
    spec["regionDim"] = str(order.index(region_oid) + 1)
    if spec["id"] in existing_ids:
        stats["skip_dup"] += 1; continue
    new_by_theme.setdefault(theme, []).append(spec)
    stats["added"] += 1

added = 0
for th in cfg["themes"]:
    for spec in new_by_theme.get(th["id"], []):
        th["indicators"].append(spec); added += 1
CFG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(stats, ensure_ascii=False), "added", added)
