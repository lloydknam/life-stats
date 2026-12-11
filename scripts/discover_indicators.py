#!/usr/bin/env python3
"""Discover KOSIS tables for catalogue indicators that do not yet have collection specs.

Uses the existing KOSIS_API_KEY secret. Results are candidates only: no table is
auto-wired until its dimensions, items, geography and period have been verified.
"""
import json, os, pathlib, sys, time, urllib.parse, urllib.request, datetime

ROOT = pathlib.Path(__file__).resolve().parent.parent
KEY = os.environ.get("KOSIS_API_KEY")
if not KEY:
    sys.exit("KOSIS_API_KEY is required")
DATA = json.loads((ROOT / "data" / "data.json").read_text(encoding="utf-8"))
CFG = json.loads((ROOT / "scripts" / "indicators.json").read_text(encoding="utf-8"))
configured = {i["id"] for t in CFG["themes"] for i in t["indicators"]}
ALIASES = {
 "youth_share":["청년인구비율","청년 인구 비율"],
 "youth_net_mig":["청년순이동률","청년 순이동률"],
 "living_pop":["생활인구","인구감소지역 생활인구"],
 "registered_foreigners":["등록외국인 현황","인구 천명당 외국인수"],
 "newlywed_hh":["신혼부부수","신혼부부 수"],
 "single_elderly":["독거노인가구비율","독거노인 가구 비율"],
 "housing_supply":["주택보급률"],
 "housing_stock":["주택수","주택 수"],
 "unsold_homes":["미분양주택현황","미분양 주택"],
 "apt_sale_index":["아파트 매매가격지수"],
 "apt_rent_index":["아파트 전세가격지수"],
 "land_price_change":["지가변동률"],
 "business_count":["전국사업체조사 사업체수","사업체수"],
 "employee_count":["전국사업체조사 종사자수","종사자수"],
 "manufacturing_share":["제조업 종사자수"],
 "service_share":["서비스업 종사자수"],
 "export_per_capita":["시도별 수출액","수출액"],
 "import_per_capita":["시도별 수입액","수입액"],
 "deposit_per_capita":["지역별 예금액","예금은행 예금액"],
 "loan_per_capita":["지역별 대출금액","예금은행 대출금액"],
 "youth_unemployment":["청년실업률","청년 실업률"],
 "nonregular_share":["비정규직 비율","비정규직 근로자"],
 "regular_share":["상용근로자 비중","상용근로자수"],
 "monthly_wage":["시군구 월평균 임금","월평균 임금"],
 "employment_insured":["고용보험 피보험자수","피보험자수"],
 "fiscal_autonomy":["재정자주도"],
 "own_revenue_share":["자체수입 비율","자체수입"],
 "local_tax_pc":["주민 1인당 지방세","지방세 수입"],
 "tax_collection_rate":["지방세 징수율"],
 "fiscal_balance":["통합재정수지 비율","통합재정수지"],
 "debt_ratio":["예산 대비 지방채무 비율","지방채무"],
 "debt_pc":["주민 1인당 지방채무","주민 1인당 채무"],
 "transfer_dependence":["이전재원 의존도","이전재원"],
 "investment_share":["투자사업 지출 비중","투자적경비 비율"],
 "local_subsidy_share":["지방보조금 비율","지방보조금"],
 "disaster_fund":["재난관리기금 적립액","재난관리기금"],
 "doctors_per_1000":["인구 천명당 의사수","의사수"],
 "beds_per_1000":["인구 천명당 병상수","병상수"],
 "emergency_facilities":["응급의료기관 현황","응급의료기관수"],
 "health_insured_share":["건강보험 적용인구","건강보험 적용인구 비율"],
 "health_cost_pc":["1인당 건강보험 진료비","지역별 의료이용"],
 "welfare_facilities":["사회복지시설수","사회복지시설 현황"],
 "welfare_workers":["사회복지시설 종사자수","사회복지시설 종사자"],
 "social_workers":["사회복지직 공무원 현원","사회복지직 공무원"],
 "childcare_per_1000":["영유아 천명당 어린이집수","어린이집수"],
 "students_per_teacher":["교원 1인당 학생수","교원당 학생수"],
 "class_size":["학급당 학생수"],
 "academy_per_10k":["학원수","학원 및 교습소"],
 "road_paved":["도로포장률"],
 "vehicles_per_1000":["자동차 등록대수","자동차등록대수"],
 "traffic_accidents":["교통사고 발생건수","교통사고"],
 "traffic_culture":["교통문화지수"],
 "fire_rate":["화재 발생건수","화재통계"],
 "safety_grade":["지역안전지수"],
 "disaster_damage_pc":["자연재해 피해액","재해연보"],
 "electricity_pc":["전력판매량","시군구 전력판매량"],
 "energy_pc":["지역에너지 소비량","최종에너지 소비"],
 "city_gas":["도시가스 보급률"],
 "water_supply":["상수도 보급률"],
 "sewerage":["하수도 보급률"],
 "waste_recycling":["생활폐기물 재활용률","폐기물 재활용"],
 "waste_pc":["1인당 생활폐기물 발생량","생활폐기물 발생량"],
 "green_ratio":["도시지역 녹지율","녹지율"],
 "libraries_per_100k":["공공도서관수","공공도서관"],
 "heritage_per_100k":["국가지정유산 현황","국가유산 현황"],
 "tourism_per_10k":["관광사업체조사","관광사업체수"]
}
def search(term):
    params={"method":"getList","apiKey":KEY,"format":"json","jsonVD":"Y","searchNm":term,"sort":"RANK","startCount":1,"resultCount":12}
    url="https://kosis.kr/openapi/statisticsSearch.do?"+urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url,timeout=45) as r:
                obj=json.loads(r.read().decode("utf-8"))
            return obj if isinstance(obj,list) else []
        except Exception:
            time.sleep(2*(attempt+1))
    return []

result={"generated":datetime.datetime.now(datetime.timezone.utc).isoformat(),"method":"KOSIS integrated search; candidate tables only","indicators":[]}
for theme in DATA.get("themes",[]):
    for ind in theme.get("indicators",[]):
        if ind["id"] in configured:
            continue
        source=ind.get("source","")
        if "KOSIS" not in source and "국가데이터처" not in source and "행정안전부" not in source:
            result["indicators"].append({"id":ind["id"],"name":ind["name"],"source":source,"status":"non-KOSIS source; manual/API integration required","candidates":[]})
            continue
        terms=ALIASES.get(ind["id"],[ind["name"]])
        seen=set(); candidates=[]
        for term in terms:
            rows=search(term)
            for row in rows:
                key=(row.get("ORG_ID"),row.get("TBL_ID"))
                if key in seen: continue
                seen.add(key)
                candidates.append({k:row.get(k) for k in ["ORG_ID","ORG_NM","TBL_ID","TBL_NM","STAT_ID","STAT_NM","STRT_PRD_DE","END_PRD_DE","LINK_URL","VW_CD","MT_ATITLE"]})
            time.sleep(0.36)
        result["indicators"].append({"id":ind["id"],"name":ind["name"],"source":source,"status":"candidate review required" if candidates else "no KOSIS search result","searchTerms":terms,"candidates":candidates[:20]})
out=ROOT/"data"/"indicator_discovery.json"
out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
print("discovered",len(result["indicators"]),"indicators; candidates",sum(len(x.get("candidates",[])) for x in result["indicators"]))
