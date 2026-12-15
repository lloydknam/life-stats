"""KOSIS 통계검색으로 '시도(광역) 단위' 통계표 후보를 찾아 data/sido_table_candidates.json 에 저장.

사용: KOSIS_API_KEY=키 python scripts/find_sido_tables.py
- 주제별 키워드로 검색 → 이름에 시도 단위 표기가 있고 시군구·읍면동 표기가 없는 표만 남김
- 이미 지표(indicators.json)에 연결된 tblId는 표시만 하고 후보에서 뺌
- 후보는 검증 전 목록이다. 지표로 연결하기 전에 항목·기간·차원을 확인해야 한다.
"""
import datetime, json, os, pathlib, re, sys, time, urllib.parse, urllib.request

KEY = os.environ.get("KOSIS_API_KEY") or sys.exit("KOSIS_API_KEY 필요")
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "sido_table_candidates.json"

KEYWORDS = [
    "시도별 인구", "시도별 주민등록인구", "시도별 이동자수", "시도별 출생아수 합계출산율", "시도별 사망자수 사망률",
    "시도별 혼인 이혼", "시도별 고령인구 비율", "시도별 외국인 인구",
    "시도별 고용률", "시도별 실업률", "시도별 취업자", "시도별 임금 근로자", "시도별 사업체수 종사자수",
    "시도별 지역내총생산", "시도별 개인소득", "시도별 가계소득 지출",
    "시도별 주택 보급률", "시도별 주택 매매가격", "시도별 전세 가격", "시도별 미분양", "시도별 자가점유율",
    "시도별 자동차 등록", "시도별 대기오염", "시도별 미세먼지", "시도별 온실가스 에너지 소비",
    "시도별 교통사고", "시도별 범죄 발생", "시도별 화재", "시도별 자살",
    "시도별 의료기관 병상", "시도별 의사수 의료인력", "시도별 기대수명", "시도별 건강보험 진료",
    "시도별 기초생활수급자", "시도별 기초연금", "시도별 장애인 등록", "시도별 보육 어린이집",
    "시도별 학교 학생수", "시도별 대학 진학", "시도별 사교육", "시도별 도서관 문화시설", "시도별 체육시설",
    "시도별 재정자립도", "시도별 지방세 세입", "시도별 재정력지수", "시도별 지방채무",
    "시도별 공원 면적", "시도별 대중교통 이용", "시도별 농가 어가", "시도별 산림",
]

SIDO_TAG = re.compile(r"시도별|시도\(|\(시도|광역|시·도|시도,|시도 ")
SUB_TAG = re.compile(r"시군구|시·군·구|시군|읍면동|읍·면·동|구별|시·군|시\/군\/구|시·도·시군구")


def search(term):
    params = {"method": "getList", "apiKey": KEY, "format": "json", "jsonVD": "Y", "searchNm": term,
              "sort": "RANK", "startCount": 1, "resultCount": 30}
    url = "https://kosis.kr/openapi/statisticsSearch.do?" + urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=45) as r:
                obj = json.loads(r.read().decode("utf-8"))
            return obj if isinstance(obj, list) else []
        except Exception:
            time.sleep(2 * (attempt + 1))
    return []


def used_tbl_ids():
    cfg = json.loads((ROOT / "scripts" / "indicators.json").read_text(encoding="utf-8"))
    return {i.get("tblId") for t in cfg["themes"] for i in t["indicators"] if i.get("tblId")}


def main():
    used = used_tbl_ids()
    found = {}
    for kw in KEYWORDS:
        for row in search(kw):
            tid, nm = row.get("TBL_ID"), (row.get("TBL_NM") or "").strip()
            if not tid or not nm:
                continue
            if not SIDO_TAG.search(nm) or SUB_TAG.search(nm):
                continue
            c = found.setdefault(tid, {"ORG_ID": row.get("ORG_ID"), "ORG_NM": row.get("ORG_NM"), "TBL_ID": tid,
                                       "TBL_NM": nm, "STRT_PRD_DE": row.get("STRT_PRD_DE"),
                                       "END_PRD_DE": row.get("END_PRD_DE"), "keywords": []})
            c["keywords"].append(kw)
            c["linked"] = tid in used
        time.sleep(0.3)
    rows = sorted(found.values(), key=lambda c: (c["linked"], -len(c["keywords"]), c["TBL_NM"]))
    OUT.write_text(json.dumps({"generated": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                               "method": "KOSIS 통계검색(시도 단위 표기, 시군구 표기 제외). 검증 전 후보",
                               "count": len(rows), "unlinked": sum(1 for r in rows if not r["linked"]),
                               "tables": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"시도 후보 표 {len(rows)}개 (미연결 {sum(1 for r in rows if not r['linked'])}개)")


if __name__ == "__main__":
    main()
