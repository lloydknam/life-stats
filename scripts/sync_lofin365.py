"""지방재정365 수집 결과(data/lofin365.json)를 지표 값(data/data.json)으로 옮긴다.

- 자치단체별로 가장 최근 회계연도 값을 쓴다.
- '본청'(예: 서울본청)은 시도 값(sidoValues)으로 넣는다.
- 1인당 지표는 시군구 인구(data.json population)로 나눈다. 단위: 천원.
- 매칭되지 않은 행은 개수만 보고한다.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "data.json"
L365 = ROOT / "data" / "lofin365.json"


def norm(s: str) -> str:
    return (s or "").replace(" ", "").strip()


def latest_rows(rows):
    """(자치단체명, 시도) 기준으로 최신 회계연도 행만 남긴다."""
    best = {}
    for r in rows:
        key = (r.get("wa_laf_hg_nm"), r.get("laf_hg_nm") or r.get("laf_cd"))
        if key not in best or int(r["fyr"]) > int(best[key]["fyr"]):
            best[key] = r
    return list(best.values())


def main() -> int:
    if not L365.exists():
        print("data/lofin365.json 없음 → 건너뜀")
        return 0
    dd = json.loads(DATA.read_text(encoding="utf-8"))
    raw = json.loads(L365.read_text(encoding="utf-8"))["datasets"]

    # 지역 매칭표: '시도|이름' → 코드, 시도 이름 → 시도
    region_by_key = {norm(r["sido"] + r["name"]): r["code"] for r in dd["regions"]}
    sidos = set(dd["sidos"])
    pop = dict(dd["population"]["sigungu"])
    pop_sido = dict(dd["population"]["sido"])

    def match(row):
        sido = row.get("wa_laf_hg_nm") or ""
        name = (row.get("laf_hg_nm") or "")
        if name.endswith("본청") or name == sido:
            return ("sido", sido) if sido in sidos else (None, None)
        key = norm(sido + name.replace(sido, "", 1))
        code = region_by_key.get(key)
        return ("sigungu", code) if code else (None, None)

    # 지표 정의: (지표 id, 데이터셋 id, 값 계산 함수, 1인당 여부)
    def val(field, per_capita=False):
        def f(row, geo_kind, geo_key):
            v = row.get(field)
            if v is None:
                return None
            if per_capita:
                people = pop.get(geo_key) if geo_kind == "sigungu" else pop_sido.get(geo_key)
                if not people:
                    return None
                return float(v) / people / 1000  # 원 → 천원 / 1인당
            return float(v)
        return f

    specs = [
        ("fiscal_balance", "fiscal_balance_settlement", val("rate")),
        ("debt_ratio", "debt_ratio", val("rate")),
        ("debt_pc", "debt_ratio", val("pfa_amt1", per_capita=True)),
        ("local_tax_pc", "local_tax_collection", val("pfin_stl_amt5", per_capita=True)),
        ("local_subsidy_share", "local_subsidy", val("lsa_rt")),
    ]

    stats = {}
    for ind_id, ds_id, fn in specs:
        if ds_id not in raw:
            stats[ind_id] = "데이터셋 없음"
            continue
        values_sg, values_sd = {}, {}
        unmatched = 0
        years = []
        for row in latest_rows(raw[ds_id]["rows"]):
            kind, geo = match(row)
            if not kind:
                unmatched += 1
                continue
            v = fn(row, kind, geo)
            if v is None:
                continue
            (values_sg if kind == "sigungu" else values_sd)[geo] = v
            years.append(int(row["fyr"]))
        dd["values"][ind_id] = values_sg
        dd["sidoValues"][ind_id] = values_sd
        yr = str(max(years)) if years else None
        for t in dd["themes"]:
            for ind in t["indicators"]:
                if ind["id"] == ind_id:
                    ind["status"] = "지방재정365 연계"
                    ind["source"] = "지방재정365"
                    ind["year"] = yr
                    ind["yearSido"] = yr
                    ind["yearSigungu"] = yr
        stats[ind_id] = f"시군구 {len(values_sg)} / 시도 {len(values_sd)} / 미매칭 {unmatched}"

    DATA.write_text(json.dumps(dd, ensure_ascii=False), encoding="utf-8")
    for k, v in stats.items():
        print(f"{k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
