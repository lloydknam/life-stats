"""Open-Meteo 시간별 기온 예보로 시군구별 '오늘 기온 예보 평균'을 구해 라이프맵(예보 기온)에 넣는다.

사용:  python scripts/openmeteo_forecast.py   (API 키 불필요)
- 시군구 대표점: hexmap/data/map.json 의 label(EPSG:5179, km, 원점 +700/+1400) → 위경도
- Open-Meteo 여러 좌표 동시 조회(쉼표 구분), 시간별 temperature_2m 중 오늘(KST) 평균
- 결과: data/forecast_temp.json 저장 + hexmap/data/map.json 의 stats.values.fcst_temp 갱신
- 데이터 출처: Open-Meteo (CC BY 4.0). 비상업 무료 한도 일 10,000회.
"""
import json
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kma_geo import tm_inverse  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MAP = ROOT / "hexmap" / "data" / "map.json"
OUT = ROOT / "data" / "forecast_temp.json"
ENDPOINT = "https://api.open-meteo.com/v1/forecast"
BATCH = 50
KST = timezone(timedelta(hours=9))


def fetch_batch(lats, lons):
    qs = (f"latitude={','.join(f'{v:.4f}' for v in lats)}"
          f"&longitude={','.join(f'{v:.4f}' for v in lons)}"
          "&hourly=temperature_2m&timezone=Asia%2FSeoul&forecast_days=2")
    req = urllib.request.Request(f"{ENDPOINT}?{qs}", headers={"User-Agent": "life-stats/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.loads(r.read().decode("utf-8"))
    # 좌표가 1개면 객체, 여러 개면 배열
    return body if isinstance(body, list) else [body]


def today_mean(block, today: str):
    h = block.get("hourly", {})
    temps = [t for ts, t in zip(h.get("time", []), h.get("temperature_2m", []))
             if ts.startswith(today) and t is not None]
    return sum(temps) / len(temps) if temps else None


def main() -> int:
    m = json.loads(MAP.read_text(encoding="utf-8"))
    today = datetime.now(KST).strftime("%Y-%m-%d")
    keys, lats, lons = [], [], []
    for k, (x, y) in m["label"].items():
        lat, lon = tm_inverse((x + 700) * 1000, (y + 1400) * 1000)
        keys.append(k); lats.append(round(lat, 4)); lons.append(round(lon, 4))
    values, failed = {}, 0
    for i in range(0, len(keys), BATCH):
        try:
            blocks = fetch_batch(lats[i:i + BATCH], lons[i:i + BATCH])
        except Exception as e:
            failed += 1
            print(f"배치 {i} 실패: {e}", file=sys.stderr)
            time.sleep(2)
            continue
        for k, b in zip(keys[i:i + BATCH], blocks):
            t = today_mean(b, today)
            if t is not None:
                values[k] = round(t, 1)
        time.sleep(0.5)
    if len(values) < len(keys) * 0.9:
        print(f"수집 {len(values)}/{len(keys)} → 기존 파일 유지", file=sys.stderr)
        return 1
    OUT.write_text(json.dumps({"updated": datetime.now(KST).isoformat(), "forecast_date": today,
                               "source": "Open-Meteo (CC BY 4.0)", "values": values,
                               "failed_batches": failed}, ensure_ascii=False, indent=1), encoding="utf-8")
    m.setdefault("stats", {}).setdefault("values", {})["fcst_temp"] = values
    MAP.write_text(json.dumps(m, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"시군구 {len(values)}개 저장 (실패 배치 {failed})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
