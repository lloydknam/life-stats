"""후보 통계표의 구조(항목·분류)를 조회해 data/table_meta.json 에 저장.
indicators.json 의 itmId / 분류 필터를 정확히 채우기 위한 사전 조사용.

사용: KOSIS_API_KEY=키 python scripts/probe_tables.py
"""
import json, os, sys, time, pathlib, urllib.parse, urllib.request

KEY = os.environ.get("KOSIS_API_KEY") or sys.exit("KOSIS_API_KEY 필요")
ROOT = pathlib.Path(__file__).resolve().parent.parent

FIXED = [
    ("101", "DT_1B34E13"), ("101", "DT_1ES3A03_A01S"), ("101", "DT_1ES3A01S"),
    ("101", "DT_1B81A23"), ("101", "INH_1B81A17"), ("101", "DT_1YL20921"),
    ("101", "DT_1YL202004"), ("133", "DT_133001N_4214"), ("101", "DT_1MH2090"),
    ("101", "DT_1C96"), ("101", "INH_1C96_04"),
    ("101", "DT_1WE2070"), ("101", "DT_1WE2071"), ("101", "DT_1MA0041"), ("101", "DT_1YL202003E"),
    ("101", "DT_1YL20321"), ("101", "DT_1YL20961"), ("101", "DT_1B040M5_1"), ("101", "DT_1B8000I"),
    ("101", "DT_1PE2008"), ("133", "DT_133N_A9811"),
    # 2차: 의료·이동·가구·사업체
    ("354", "DT_HIRA4B"), ("354", "DT_HIRA4U"), ("354", "DT_HIRA4F"), ("354", "DT_HIRA4Q"),
    ("101", "INH_1B26001_A021"), ("101", "DT_1B26001_A01"), ("101", "DT_1IN2030"),
    ("101", "DT_1PL1502"), ("101", "DT_1JC1515"), ("101", "DT_1JC1501"), ("101", "DT_1JC1505"),
    ("101", "DT_1BD1035"), ("101", "DT_6BD1135"), ("142", "DT_BR11_A008"), ("101", "DT_1IN1502"),
    ("101", "DT_1B040A3"), ("101", "DT_1JC1723"),
    # 3차: 수급·범죄·문화·공원
    ("101", "DT_1YL13801E"), ("101", "DT_1YL3001"), ("101", "DT_1YL3401"), ("101", "DT_1YL20912"),
    ("113", "DT_113_STBL_1011886"), ("113", "DT_113_STBL_1024578"),
    # 4차: 외국인 세대·사업체·자동차·어린이집
    ("101", "DT_1B040B3"), ("118", "DT_118N_SAUPM78"), ("426", "DT_426002_001"),
    # 5차: 청년 지표·생활인구·신혼부부
    ("101", "DT_1YL20643"), ("101", "DT_1YL20642"), ("101", "DT_1YL12001E"), ("101", "DT_1YL12002E"),
    ("101", "DT_1NW2036"), ("101", "DT_1NW1028"),
    # 6차: e-지방지표 시군구 후보 (안전·학원·제조업·사회복지 종사자)
    ("101", "DT_1YL20341"), ("101", "DT_1YL21191"), ("101", "DT_1YL5802"), ("101", "DT_1YL13102"),
    ("460", "TX_315_2009_H1126"), ("460", "TX_315_2009_H1054"), ("460", "TX_315_2009_H1055"), ("460", "TX_315_2009_H1056"),
    # 7차: 2순위 후보 (사회복지 공무원, 도시가스 보급률, 자연재해 피해)
    ("101", "DT_1YL20261"), ("110", "TX_110_2009_H1006_3"), ("101", "DT_1YL20061"), ("110", "DT_110001_A023"),
    ("101", "DT_1YL202106E"), ("110", "DT_156003_013"),
    # 8차: 시군구 후보 (기초수급, 경제활동인구, 고용률, 자동차 검사)
    ("749", "DT_74901_K001030"), ("101", "DT_1ES3A01S"), ("101", "DT_1ES3A02S"), ("101", "DT_1ES3A03_A01S"),
    ("426", "DT_426002_001"),
    # 9차: 건강보험 적용인구 (시군구)
    ("350", "DT_35006_N003"),
    # 10차: 시군구 표 크롤(data/kosis_sigungu_tables.json) 주요분류 1차 후보
    # 지역사회건강조사 (질병관리청, 시군구 비율 지표)
    ("177", "DT_H_SM"), ("177", "DT_117075_H_DR_HIGH_WH"), ("177", "DT_117075_MEA_OBE"),
    ("177", "DT_H_EX_WALK"), ("177", "DT_H_EX_PHY"), ("177", "DT_117075_H_HEALTHY"),
    ("177", "DT_H_MENTAL_STRESS"), ("177", "DT_H_MENTAL_DEPRESS"), ("177", "DT_HEALTH_RECOG"),
    ("177", "DT_117075_HEALTH_EQ_5D"), ("177", "DT_HYPER_DOCTOR"), ("177", "DT_DIA_DOCTOR"),
    ("177", "DT_117075_NECE_NTR02"), ("177", "DT_H_BELT"), ("177", "DT_117075_DIE_BF02"),
    ("177", "DT_INFLUENZA"),
    # 건강검진통계 (일반·암검진 수검, 대사증후군)
    ("350", "DT_35007_N001"), ("350", "DT_35007_N009"), ("350", "DT_35007_N135"),
    # 지역별고용조사 (통근·종사상지위·지역활동인구)
    ("101", "DT_1ES3A11S"), ("101", "DT_1ES3A07S"), ("101", "DT_1ES3C08S"),
    # 인구총조사 (고령자 세대구성·장애인·다문화·이주배경·주거면적·미성년 자녀 가구)
    ("101", "DT_1IN2010"), ("101", "DT_1DP2040"), ("101", "DT_1JD1501"), ("101", "DT_1MB2080"),
    ("101", "DT_1JC1521"), ("101", "DT_1BC1601"),
    # 국내인구이동통계 (이동률·전입사유)
    ("101", "DT_1B26006"), ("101", "DT_1B26B21"),
    # 인구동향조사 (평균 출산연령·사망률·평균초혼연령)
    ("101", "DT_1B81A28"), ("101", "DT_1B80A18"), ("101", "DT_1B83A09"),
    # 11차: 추계인구(시도) 후보 검증
    ("101", "DT_1BPB001E"),
]

MAX_TABLES = int(os.environ.get("MAX_TABLES", "100000"))  # 카탈로그 전체 대상 (시간 예산은 아래 20분으로 제한)


def get(url):
    for a in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            err = str(e)
            time.sleep(1.5 * (a + 1))
    return {"err": "exc", "errMsg": err}


def meta(org, tbl, typ):
    q = urllib.parse.urlencode({"method": "getMeta", "apiKey": KEY, "format": "json", "jsonVD": "Y",
                                "type": typ, "orgId": org, "tblId": tbl})
    return get("https://kosis.kr/openapi/statisticsData.do?" + q)


# 후보 파일에서 시군구 표 추가 (국가데이터처·국세청 등 전국 단위 기관 위주)
tables = list(FIXED)
cand = ROOT / "data" / "table_candidates.json"
if cand.exists():
    seen = set(tables)
    for rows in json.loads(cand.read_text(encoding="utf-8")).values():
        for x in rows:
            if "error" in x or not x.get("TBL_ID"):
                continue
            key = (x["ORG_ID"], x["TBL_ID"])
            nm = x.get("TBL_NM") or ""
            if key in seen or x["ORG_ID"] in ("203", "201") or not any(k in nm for k in ("시군구", "시·군·구", "시도/시/군/구")):
                continue
            seen.add(key)
            tables.append(key)

# 시군구 크롤 카탈로그(data/kosis_sigungu_tables.json) 전체 표도 조사 대상에 추가
sig = ROOT / "data" / "kosis_sigungu_tables.json"
if sig.exists():
    seen = set(tables)
    for t in json.loads(sig.read_text(encoding="utf-8")).get("tables", []):
        key = (t.get("ORG_ID"), t.get("TBL_ID"))
        if key[0] and key[1] and key not in seen:
            seen.add(key)
            tables.append(key)

out = {}
prev = ROOT / "data" / "table_meta.json"
if prev.exists():
    out = {k: v for k, v in json.loads(prev.read_text(encoding="utf-8")).items() if "objs" in v and v.get("v") == 2}  # 이미 조사한 표는 건너뜀
T0 = time.time()
(ROOT / "data").mkdir(exist_ok=True)
for org, tbl in tables[:MAX_TABLES]:  # 이미 조사한 표는 건너뛰므로 여러 번 돌려 이어서 조사
    if tbl in out:
        continue
    if time.time() - T0 > 20 * 60:
        break
    itm = meta(org, tbl, "ITM")
    entry = {"orgId": org, "v": 2}
    if isinstance(itm, list):
        grp = {}
        for r in itm:
            oid = r.get("OBJ_ID") or "(항목)"
            g = grp.setdefault(oid, {"OBJ_NM": r.get("OBJ_NM"), "sn": r.get("OBJ_ID_SN"), "n": 0, "sample": [], "codes_len": {}})
            g["n"] += 1
            code = str(r.get("ITM_ID"))
            g["codes_len"][str(len(code))] = g["codes_len"].get(str(len(code)), 0) + 1
            if len(g["sample"]) < 45:
                g["sample"].append(f'{code}:{r.get("ITM_NM")}' + (f'[{r.get("UNIT_NM")}]' if r.get("UNIT_NM") else ""))
        entry["objs"] = grp
        entry["raw_first"] = itm[:2]
    else:
        entry["err"] = itm
    out[tbl] = entry
    (ROOT / "data" / "table_meta.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    time.sleep(0.2)

(ROOT / "data").mkdir(exist_ok=True)
(ROOT / "data" / "table_meta.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print("tables", len(out))
