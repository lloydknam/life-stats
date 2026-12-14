"""기상청 단기예보(getVilageFcst)로 시군구별 '오늘 기온 예보 평균'을 구해 라이프맵에 넣는다.

사용:  KMA_API_KEY=키 python scripts/kma_forecast.py
- 시군구 대표점: hexmap/data/map.json 의 label(EPSG:5179, km, 원점 +700/+1400) → 위경도 → 기상청 격자(nx, ny)
- 결과: data/kma_forecast.json 저장 + hexmap/data/map.json 의 stats.values.fcst_temp 갱신
- 키가 없거나 전부 실패하면 기존 파일을 건드리지 않고 종료
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kma_geo import tm_inverse, kma_grid  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MAP = ROOT / "hexmap" / "data" / "map.json"
OUT = ROOT / "data" / "kma_forecast.json"
ENDPOINT = "https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst"
BASE_TIMES = ["0200", "0500", "0800", "1100", "1400", "1700", "2000", "2300"]
KST = timezone(timedelta(hours=9))


def base_datetime(now: datetime):
    """아직 발표 전이 아닌 가장 최근 발표시각(발표 후 10분 뒤부터 사용 가능)."""
    t = now - timedelta(minutes=10)
    hhmm = t.strftime("%H%M")
    avail = [b for b in BASE_TIMES if b <= hhmm]
    if avail:
        return t.strftime("%Y%m%d"), avail[-1]
    return (t - timedelta(days=1)).strftime("%Y%m%d"), "2300"


def fetch_grid(key, nx, ny, base_date, base_time):
    url = (f"{ENDPOINT}?serviceKey={key}&pageNo=1&numOfRows=1000&dataType=JSON"
           f"&base_date={base_date}&base_time={base_time}&nx={nx}&ny={ny}")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "life-stats/1.0"}), timeout=30) as r:
        body = json.loads(r.read().decode("utf-8"))
    header = body["response"]["header"]
    if header.get("resultCode") not in ("00", "NORMAL_SERVICE"):
        raise RuntimeError(f"{header.get('resultCode')} {header.get('resultMsg')}")
    return body["response"]["body"]["items"]["item"]


def today_temp_mean(items, today: str):
    """오늘 날짜 TMP(1시간 기온) 예보의 평균. TMP가 없으면 TMX·TMN 평균."""
    tmp = [float(i["fcstValue"]) for i in items if i["category"] == "TMP" and i["fcstDate"] == today]
    if tmp:
        return sum(tmp) / len(tmp)
    mx = [float(i["fcstValue"]) for i in items if i["category"] == "TMX" and i["fcstDate"] == today]
    mn = [float(i["fcstValue"]) for i in items if i["category"] == "TMN" and i["fcstDate"] == today]
    if mx and mn:
        return (mx[0] + mn[0]) / 2
    return None


def main() -> int:
    key = os.environ.get("KMA_API_KEY", "").strip()
    if not key:
        print("KMA_API_KEY 없음 → 건너뜀")
        return 0
    m = json.loads(MAP.read_text(encoding="utf-8"))
    now = datetime.now(KST)
    base_date, base_time = base_datetime(now)
    today = now.strftime("%Y%m%d")
    # 시군구 대표점 → 격자 (같은 격자는 한 번만 호출)
    region_grid = {}
    for k, (x, y) in m["label"].items():
        lat, lon = tm_inverse((x + 700) * 1000, (y + 1400) * 1000)
        region_grid[k] = kma_grid(lat, lon)
    cache, values, failed, streak = {}, {}, 0, 0
    for k, g in region_grid.items():
        if g not in cache:
            try:
                cache[g] = today_temp_mean(fetch_grid(key, g[0], g[1], base_date, base_time), today)
                streak = 0
            except Exception as e:  # 한 격자 실패가 전체를 막지 않게
                failed += 1
                streak += 1
                cache[g] = None
                if failed <= 3:
                    print(f"격자 {g} 실패: {e}", file=sys.stderr)
                if streak >= 10:  # 키·권한 문제로 연속 실패하면 즉시 중단
                    print("연속 10회 실패 → 중단 (인증키 활성화·활용 상태 확인 필요)", file=sys.stderr)
                    break
            time.sleep(0.1)
        if cache[g] is not None:
            values[k] = round(cache[g], 1)
    if not values:
        print("수집 0건 → 기존 파일 유지", file=sys.stderr)
        return 1
    OUT.write_text(json.dumps({"updated": now.isoformat(), "base": base_date + base_time,
                               "forecast_date": today, "values": values, "failed_grids": failed},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    m.setdefault("stats", {}).setdefault("values", {})["fcst_temp"] = values
    MAP.write_text(json.dumps(m, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"시군구 {len(values)}개 저장 (격자 {len(cache)}개, 실패 {failed})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
