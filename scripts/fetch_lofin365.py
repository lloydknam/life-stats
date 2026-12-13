"""지방재정365(lofin365) 오픈API 수집기.

사용:  LOFIN365_KEY=키 python scripts/fetch_lofin365.py

- 데이터셋별 요청주소(LIMHJ 등)를 scripts/lofin365.json 에서 읽음
- 회계연도별·페이지별로 호출해 행을 모음
- 결과는 data/lofin365.json 에 저장 (raw 행 그대로 + 자치단체코드 기준 인덱스)
- 키가 없거나 호출이 실패하면 기존 파일을 건드리지 않고 종료
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "scripts" / "lofin365.json"
OUT = ROOT / "data" / "lofin365.json"
BASE = "https://www.lofin365.go.kr/lf/hub/"
PAGE_SIZE = 100
TIMEOUT = 60
RETRIES = 3


def call(code: str, key: str, params: dict) -> dict:
    q = {"Key": key, "Type": "json", "pIndex": 1, "pSize": PAGE_SIZE, **params}
    url = BASE + code + "?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={"User-Agent": "life-stats/1.0"})
    last = None
    for attempt in range(RETRIES):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return json.loads(r.read().decode("utf-8"))
        except OSError as e:  # 타임아웃·연결 오류는 재시도
            last = e
            time.sleep(5 * (attempt + 1))
    raise last


def extract_rows(payload: dict, code: str):
    """응답에서 (총건수, 행 리스트, 결과코드) 추출. 응답 구조가 바뀌어도 최대한 찾아본다."""
    body = payload.get(code) or next(
        (v for v in payload.values() if isinstance(v, list)), []
    )
    total, rows, result = None, [], None
    for part in body:
        if not isinstance(part, dict):
            continue
        for h in part.get("head", []) or []:
            if "list_total_count" in h:
                total = h["list_total_count"]
            if "RESULT" in h:
                result = h["RESULT"].get("CODE")
        if "row" in part:
            rows = part["row"]
    return total, rows, result


def fetch_dataset(ds: dict, key: str, years: list[str]) -> list[dict]:
    out = []
    for fyr in years:
        page = 1
        while True:
            params = {**ds.get("params", {}), "fyr": fyr, "pIndex": page}
            payload = call(ds["code"], key, params)
            total, rows, result = extract_rows(payload, ds["code"])
            if result and result != "INFO-000":
                raise RuntimeError(f"{ds['code']} {fyr}: {result}")
            out.extend(rows)
            if not rows or total is None or page * PAGE_SIZE >= int(total):
                break
            page += 1
            time.sleep(0.2)
    return out


def main() -> int:
    key = os.environ.get("LOFIN365_KEY", "").strip()
    if not key:
        print("LOFIN365_KEY 없음 → 건너뜀")
        return 0
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    result = {"updated": time.strftime("%Y-%m-%d"), "datasets": {}}
    failed = []
    for ds in cfg["datasets"]:
        try:
            rows = fetch_dataset(ds, key, ds.get("years", cfg["years"]))
            result["datasets"][ds["id"]] = {"code": ds["code"], "rows": rows}
            print(f"{ds['id']}: {len(rows)}행")
        except Exception as e:  # 한 데이터셋 실패가 전체를 막지 않게
            failed.append(ds["id"])
            print(f"{ds['id']} 실패: {e}", file=sys.stderr)
    if not result["datasets"]:
        print("수집 성공 0건 → 기존 파일 유지", file=sys.stderr)
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    print(f"저장: {OUT} (실패: {failed or '없음'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
