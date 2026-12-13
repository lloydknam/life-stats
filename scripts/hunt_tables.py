"""연계 대기 지표의 시군구 통계표를 KOSIS에서 찾아 구조·표본까지 확인한다 → data/hunt.json

사용: KOSIS_API_KEY=키 python scripts/hunt_tables.py
각 지표마다 검색어로 통계표를 찾고, 이름에 시군구 표시가 있는 표는 항목 메타와
최근 1개 시점 자료 표본(지역 수·항목 이름)을 받아 둔다. indicators.json 설정용 사전 조사.
"""
import json, os, re, sys, time, pathlib, urllib.parse, urllib.request

KEY = os.environ.get("KOSIS_API_KEY") or sys.exit("KOSIS_API_KEY 필요")
ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = "https://kosis.kr/openapi/"

KW = {
    "registered_foreigners": ["등록외국인 시군구", "외국인주민 현황 시군구", "체류외국인 시군구"],
    "beds_per_1000": ["병상수 시도/시/군/구", "인구 천명당 병상수", "시군구별 병상 현황"],
    "emergency_facilities": ["응급의료기관 시군구", "응급의료시설 수 시도/시/군/구"],
    "health_insured_share": ["건강보험적용인구현황 시도/시/군/구", "의료보장 적용인구 시군구"],
    "health_cost_pc": ["진료형태별 진료현황 시도/시/군/구", "1인당 진료비 시군구", "건강보험 진료비 시군구"],
    "welfare_facilities": ["사회복지시설 시도/시/군/구", "사회복지시설 수 시군구", "노인복지시설 시군구"],
    "welfare_workers": ["사회복지시설 종사자 시군구", "사회복지 종사자 시도/시/군/구"],
    "social_workers": ["사회복지전담 공무원 시도/시/군/구", "사회복지전담공무원 시군구"],
    "monthly_wage": ["시군구 월평균 임금", "시군구 임금 근로자"],
    "employment_insured": ["고용보험 피보험자 시군구", "고용보험 피보험자 시도/시/군/구"],
    "business_count": ["시군구별 산업대분류별 사업체 수", "사업체수 시도/시/군/구", "전국사업체조사 시군구 사업체수"],
    "employee_count": ["시군구별 산업대분류별 종사자 수", "종사자수 시도/시/군/구"],
    "manufacturing_share": ["제조업 종사자수 시도/시/군/구"],
    "service_share": ["서비스업 종사자 시도/시/군/구", "서비스업 종사자수 시군구"],
    "export_per_capita": ["시군구 수출 실적", "지역별 수출입 시군구", "시군구별 수출액"],
    "deposit_per_capita": ["시군구 예금 잔액", "예금은행 지역별 시군구", "금융기관 예금 시군구"],
    "loan_per_capita": ["시군구 대출금 잔액", "금융기관 대출 시군구"],
    "housing_stock": ["주택의 종류별 주택 시군구", "주택수 시도/시/군/구"],
    "unsold_homes": ["미분양주택 시군구", "시군구별 미분양 현황"],
    "apt_sale_index": ["아파트 매매가격지수 시군구", "주간 아파트 매매가격지수", "월간 아파트 매매가격지수"],
    "apt_rent_index": ["아파트 전세가격지수 시군구", "월간 아파트 전세가격지수"],
    "land_price_change": ["지가변동률 시군구", "시군구별 지가변동률"],
    "fiscal_autonomy": ["재정자주도 시도/시/군/구", "재정자주도 시군구"],
    "own_revenue_share": ["자체수입 비율 시군구", "자체수입 시도/시/군/구"],
    "local_tax_pc": ["주민1인당 지방세 부담액", "지방세 부담액 시도/시/군/구", "1인당 지방세 시군구"],
    "tax_collection_rate": ["지방세 징수율 시도/시/군/구", "지방세 징수율 시군구"],
    "fiscal_balance": ["통합재정수지 시군구", "통합재정수지 비율 시도/시/군/구"],
    "debt_ratio": ["지방채무 시도/시/군/구", "예산대비 채무비율 시군구"],
    "debt_pc": ["주민1인당 채무 시군구", "지방채무 현황 시군구"],
    "transfer_dependence": ["이전재원 시군구", "의존재원 시도/시/군/구", "지방교부세 시군구 세입"],
    "investment_share": ["투자사업비 비중 시군구", "세출 성질별 시군구"],
    "local_subsidy_share": ["지방보조금 시군구", "민간이전 경비 시군구"],
    "fire_rate": ["화재발생 시도/시/군/구", "화재 발생 현황 시군구"],
    "safety_grade": ["지역안전등급 시도/시/군/구", "지역안전지수"],
    "disaster_damage_pc": ["자연재해 피해 시군구", "자연재난 피해액 시군구"],
    "libraries_per_100k": ["공공도서관 시도/시/군/구", "공공도서관 수 시군구", "인구 백만명당 공공도서관"],
    "heritage_per_100k": ["국가유산 지정 시군구", "문화재 지정 현황 시군구"],
    "tourism_per_10k": ["관광사업체 시군구", "관광사업체 등록 시도/시/군/구"],
    "childcare_per_1000": ["어린이집 시도/시/군/구", "보육시설 수 시군구", "영유아 천명당 보육시설"],
    "students_per_teacher": ["교원 1인당 학생수 시도/시/군/구", "교원1인당 학생수 시군구"],
    "class_size": ["학급당 학생수 시도/시/군/구", "학급당 학생수 시군구"],
    "road_paved": ["도로포장률 시도/시/군/구", "도로 포장률 시군구"],
    "vehicles_per_1000": ["자동차등록대수 시도/시/군/구", "천명당 자동차등록대수", "자동차 등록 현황 시군구"],
    "traffic_accidents": ["교통사고 발생건수 시도/시/군/구", "교통사고 시군구", "자동차 천대당 교통사고"],
    "traffic_culture": ["교통문화지수 시도/시/군/구"],
    "electricity_pc": ["시군구별 전력판매량", "전력 판매량 시군구"],
    "energy_pc": ["에너지 소비량 시군구", "지역에너지통계 시군구"],
    "city_gas": ["도시가스 보급률 시군구", "도시가스 보급률 시도/시/군/구"],
    "water_supply": ["상수도 보급률 시도/시/군/구", "상수도 보급률 시군구"],
    "sewerage": ["하수도 보급률 시도/시/군/구", "하수도 보급률 시군구"],
    "waste_recycling": ["생활폐기물 재활용률 시도/시/군/구", "생활폐기물 재활용 시군구"],
    "waste_pc": ["1인당 생활폐기물 발생량 시도/시/군/구", "생활폐기물 발생량 시군구"],
    "green_ratio": ["1인당 도시공원 조성면적 시도/시/군/구", "도시공원 면적 시군구", "녹지 면적 시군구"],
}
KW2 = {
    "employee_total": ["종사자수(등록기반)(시도/시/군/구)", "전체 종사자수 시도/시/군/구", "산업별 종사자수(등록기반)"],
    "service_emp": ["서비스업 종사자수(등록기반)(시도/시/군/구)", "서비스업 종사자수 시도/시/군/구"],
    "libraries_per_100k": ["도서관 시도/시/군/구", "공공도서관 수 시도/시/군/구", "인구 십만명당 도서관", "1인당 장서수"],
    "culture_misc": ["문화기반시설 시도/시/군/구", "인구 십만명당 문화기반시설"],
    "tourism_per_10k": ["관광숙박 시도/시/군/구", "관광사업체 현황 시군구", "숙박업 사업체 시도/시/군/구"],
    "heritage_per_100k": ["국가지정문화유산 시도/시/군/구", "지정문화재 시도/시/군/구", "국가유산 현황 시군구"],
    "city_gas": ["도시가스 보급률(시도/시/군/구)", "도시가스 공급 시군구", "도시가스 수요가 시군구"],
    "electricity_pc": ["전력사용량 시도/시/군/구", "1인당 전력사용량", "가정용 전력 시군구", "전력 판매 시군구별"],
    "energy_pc": ["에너지 사용량 시군구", "온실가스 배출량 시군구", "1인당 온실가스 시도/시/군/구"],
    "local_tax_pc": ["주민1인당 지방세(시도/시/군/구)", "지방세 징수액 시도/시/군/구", "지방세 부과 징수 시군구", "1인당 지방세부담액"],
    "debt_pc": ["주민1인당 채무 시도/시/군/구", "지방채무 잔액 시도/시/군/구", "채무 시도/시/군/구"],
    "fiscal_misc": ["지방재정 시도/시/군/구", "세입 시도/시/군/구", "세출 시도/시/군/구", "통합재정수지(시도/시/군/구)", "사회복지예산 비중 시도/시/군/구"],
    "unsold_homes": ["미분양주택현황 시군구", "공사완료후 미분양 시군구", "미분양 시도/시/군/구"],
    "apt_rent_index": ["전세가격지수 시군구", "아파트 전세 실거래가격지수", "전세가격 시군구"],
    "land_price_change": ["지가변동률(시도/시/군/구)", "지가 변동률 시군구 연간"],
    "disaster_damage_pc": ["자연재해 피해액 시도/시/군/구", "재해 피해 시군구", "풍수해 피해 시군구"],
    "emergency_facilities": ["응급의료기관 시도/시/군/구", "응급의료 시설 시군구", "응급실 시군구"],
    "employment_insured": ["고용보험 피보험자 시군구", "고용보험 가입 시도/시/군/구", "피보험자 지역별"],
    "monthly_wage": ["월평균임금 시도/시/군/구", "임금 시도/시/군/구", "근로자 1인당 임금 시군구"],
    "social_workers": ["사회복지 공무원 시도/시/군/구", "공무원 1인당 주민수 시도/시/군/구", "공무원 수 시도/시/군/구"],
    "welfare_workers": ["사회복지시설 종사자 시도/시/군/구", "복지시설 종사자수 시군구"],
    "export_per_capita": ["수출 시도/시/군/구", "시군구 수출입", "지역별 수출 시군구"],
    "deposit_per_capita": ["예금 시도/시/군/구", "금융기관 수신 시군구", "예금은행 시군구"],
    "health_cost_pc": ["1인당 진료비 시도/시/군/구", "1인당 의료비 시군구"],
    "car_fail_rate": ["자동차 검사 부적합 시도/시/군/구"],
    "registered_foreigners": ["등록외국인 시도/시/군/구", "외국인 주민 비율 시도/시/군/구"],
}
if os.environ.get("ROUND") == "2":
    KW = KW2
MARK = ("시군구", "시·군·구", "시/군/구", "시도/시/군/구", "시,군,구", "시군별", "시·군별")
OLD = 2019   # 이보다 오래 끝난 표는 제외


def get(url):
    err = ""
    for a in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            err = str(e)
            time.sleep(1.5 * (a + 1))
    return {"err": "exc", "errMsg": err}


def search(kw, vw):
    q = {"method": "getList", "apiKey": KEY, "format": "json", "jsonVD": "Y",
         "searchNm": kw, "resultCount": 25, "startCount": 1}
    if vw:
        q["vwCd"] = vw
    r = get(BASE + "statisticsSearch.do?" + urllib.parse.urlencode(q))
    return r if isinstance(r, list) else []


def meta(org, tbl):
    q = urllib.parse.urlencode({"method": "getMeta", "apiKey": KEY, "format": "json", "jsonVD": "Y",
                                "type": "ITM", "orgId": org, "tblId": tbl})
    return get(BASE + "statisticsData.do?" + q)


def sample(org, tbl, objs, rsn):
    """최근 1개 시점, 지역 분류만 ALL, 나머지 분류는 첫 코드(보통 '계')로 받아 지역 행을 본다."""
    q = {"method": "getList", "apiKey": KEY, "format": "json", "jsonVD": "Y",
         "orgId": org, "tblId": tbl, "itmId": "ALL", "newEstPrdCnt": 1}
    for o in objs:
        n = o["sn"]
        q[f"objL{n}"] = "ALL" if n == rsn else o["first"]
    for pd in ["Y", "H", "Q", "M"]:
        q["prdSe"] = pd
        r = get(BASE + "Param/statisticsParameterData.do?" + urllib.parse.urlencode(q))
        if isinstance(r, list):
            return pd, r
    return None, r


out = {}
prev = ROOT / "data" / ("hunt2.json" if os.environ.get("ROUND") == "2" else "hunt.json")
if prev.exists():
    out = json.loads(prev.read_text(encoding="utf-8"))
done_tbl = {}
T0 = time.time()
for ind, kws in KW.items():
    if ind in out and out[ind].get("tables"):
        continue
    found = {}
    for kw in kws:
        for vw in ("MT_ZTITLE", None):
            for x in search(kw, vw):
                nm, tid = x.get("TBL_NM") or "", x.get("TBL_ID")
                end = re.match(r"\d{4}", str(x.get("END_PRD_DE") or ""))
                if not tid or tid in found or not any(m in nm for m in MARK):
                    continue
                if end and int(end.group()) < OLD:
                    continue
                found[tid] = {"org": x.get("ORG_ID"), "tbl": tid, "name": nm, "orgNm": x.get("ORG_NM"),
                              "stat": x.get("STAT_NM"), "end": x.get("END_PRD_DE"), "kw": kw}
            time.sleep(0.15)
    tables = []
    for t in list(found.values())[:8]:
        if time.time() - T0 > 40 * 60:
            break
        if t["tbl"] in done_tbl:
            tables.append({**t, "same": True}); continue
        m = meta(t["org"], t["tbl"])
        if not isinstance(m, list):
            t["err"] = str(m)[:200]; tables.append(t); continue
        grp = {}
        for r in m:
            oid = r.get("OBJ_ID") or "ITEM"
            g = grp.setdefault(oid, {"name": r.get("OBJ_NM"), "sn": r.get("OBJ_ID_SN"), "n": 0, "first": str(r.get("ITM_ID")), "codes": []})
            g["n"] += 1
            if len(g["codes"]) < 25:
                g["codes"].append(f'{r.get("ITM_ID")}:{r.get("ITM_NM")}' + (f'[{r.get("UNIT_NM")}]' if r.get("UNIT_NM") else ""))
        t["objs"] = grp
        objs = [{"sn": int(g["sn"]), "first": g["first"], "name": g["name"] or ""} for k, g in grp.items() if k != "ITEM" and str(g.get("sn") or "").isdigit()]
        rsn = next((o["sn"] for o in objs if re.search(r"시군|시도|지역|행정구역|자치단체|시·군|시/군", o["name"])), 1)
        t["regionDim"] = rsn
        pd, rows = sample(t["org"], t["tbl"], objs, rsn)
        if pd:
            regs = {}
            for r in rows:
                regs.setdefault(r.get(f"C{rsn}"), r.get(f"C{rsn}_NM"))
            lens = {}
            for c in regs:
                lens[str(len(str(c)))] = lens.get(str(len(str(c))), 0) + 1
            t["sample"] = {"prdSe": pd, "period": rows[0].get("PRD_DE") if rows else None, "rows": len(rows),
                           "regions": len(regs), "codeLens": lens,
                           "regionSample": [f"{c}:{n}" for c, n in list(regs.items())[:12]],
                           "items": sorted({f'{r.get("ITM_ID")}:{r.get("ITM_NM")}[{r.get("UNIT_NM")}]' for r in rows})[:15],
                           "rowSample": [{k: r.get(k) for k in ("C1", "C1_NM", "C2_NM", "C3_NM", "ITM_NM", "DT", "UNIT_NM")} for r in rows[:4]]}
        else:
            t["sampleErr"] = str(rows)[:200]
        done_tbl[t["tbl"]] = True
        tables.append(t)
        time.sleep(0.2)
    out[ind] = {"tables": tables, "nFound": len(found)}
    prev.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(ind, len(found), [t["tbl"] for t in tables])

prev.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
