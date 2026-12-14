"""지방재정365 오픈API 탐색기: 데이터셋별 샘플 1회 호출로 필드·단위·기간을 카탈로그로 저장.

사용:  LOFIN365_KEY=키 python scripts/discover_lofin365.py
- 대상: scripts/lofin365.json 의 datasets + scripts/lofin365_extra_codes.json (있으면)
- 결과: data/lofin365_catalog.json  (데이터셋 코드별 필드명, 샘플 행 5개, 총건수, 지역 단위)
- 키가 없거나 호출이 전부 실패하면 기존 카탈로그를 건드리지 않음
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_lofin365 import call, extract_rows  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "scripts" / "lofin365.json"
EXTRA = ROOT / "scripts" / "lofin365_extra_codes.json"
OUT = ROOT / "data" / "lofin365_catalog.json"
SAMPLE = 5


def targets():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    seen = {}
    for ds in cfg["datasets"]:
        seen[ds["code"]] = {"id": ds["id"], "name": ds.get("name", ""), "years": cfg["years"]}
    if EXTRA.exists():
        for item in json.loads(EXTRA.read_text(encoding="utf-8")):
            seen.setdefault(item["code"], {"id": item.get("id", item["code"]), "name": item.get("name", ""), "years": item.get("years", [])})
    return seen


def main() -> int:
    key = os.environ.get("LOFIN365_KEY", "").strip()
    if not key:
        print("LOFIN365_KEY 없음 → 건너뜀")
        return 0
    catalog, failed = {}, []
    for code, meta in targets().items():
        try:
            year = (meta["years"] or ["2025"])[-1]
            payload = call(code, key, {"fyr": year, "pSize": SAMPLE, "pIndex": 1})
            total, rows, result = extract_rows(payload, code)
            if result and result != "INFO-000":
                raise RuntimeError(result)
            fields = sorted({k for r in rows for k in r.keys()})
            regions = sorted({r.get("laf_cd", "")[:2] for r in rows if r.get("laf_cd")})
            catalog[code] = {
                "id": meta["id"], "name": meta["name"], "year": year, "total": total,
                "fields": fields, "sample": rows, "sample_sido_codes": regions,
            }
            print(f"{code}: 필드 {len(fields)}개, 총 {total}건")
        except Exception as e:  # 한 코드 실패가 전체를 막지 않게
            failed.append(code)
            print(f"{code} 실패: {e}", file=sys.stderr)
        time.sleep(0.3)
    if not catalog:
        print("카탈로그 0건 → 기존 파일 유지", file=sys.stderr)
        return 1
    OUT.write_text(json.dumps({"updated": time.strftime("%Y-%m-%d"), "datasets": catalog}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장: {OUT} (실패: {failed or '없음'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
