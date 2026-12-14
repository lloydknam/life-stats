"""Open-Meteo 시간별 기온 예보로 시군구별 '오늘 기온 예보 평균'을 구해 라이프맵(예보 기온)에 넣는다.

사용:  python scripts/openmeteo_forecast.py   (API 키 불필요)
- 시군구 대표점: hexmap/data/map.json 의 label(EPSG:5179, km, 원점 +700/+1400) → 위경도
- Open-Meteo 여러 좌표 동시 조회(쉼표 구분): 오늘(KST) 시간별 기온 평균, 강수량 합계, 구름량 평균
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
AQ_ENDPOINT = "https://air-quality-api.open-meteo.com/v1/air-quality"
BATCH = 50
KST = timezone(timedelta(hours=9))


def fetch_batch(lats, lons):
    qs = (f"latitude={','.join(f'{v:.4f}' for v in lats)}"
          f"&longitude={','.join(f'{v:.4f}' for v in lons)}"
          "&hourly=temperature_2m,precipitation,cloud_cover,precipitation_probability,wind_speed_10m,uv_index&wind_speed_unit=ms&timezone=Asia%2FSeoul&forecast_days=2")
    req = urllib.request.Request(f"{ENDPOINT}?{qs}", headers={"User-Agent": "life-stats/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.loads(r.read().decode("utf-8"))
    # 좌표가 1개면 객체, 여러 개면 배열
    return body if isinstance(body, list) else [body]


def fetch_aq(lats, lons):
    qs = (f"latitude={','.join(f'{v:.4f}' for v in lats)}"
          f"&longitude={','.join(f'{v:.4f}' for v in lons)}"
          "&hourly=pm2_5&timezone=Asia%2FSeoul&forecast_days=2")
    req = urllib.request.Request(f"{AQ_ENDPOINT}?{qs}", headers={"User-Agent": "life-stats/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.loads(r.read().decode("utf-8"))
    return body if isinstance(body, list) else [body]


def today_stat(block, today: str, var: str, how: str):
    """오늘(KST) 시간별 값의 평균(mean), 합계(sum), 최대(max)."""
    h = block.get("hourly", {})
    vals = [v for ts, v in zip(h.get("time", []), h.get(var, []))
            if ts.startswith(today) and v is not None]
    if not vals:
        return None
    if how == "max":
        return max(vals)
    return sum(vals) / len(vals) if how == "mean" else sum(vals)


def main() -> int:
    m = json.loads(MAP.read_text(encoding="utf-8"))
    today = datetime.now(KST).strftime("%Y-%m-%d")
    keys, lats, lons = [], [], []
    for k, (x, y) in m["label"].items():
        lat, lon = tm_inverse((x + 700) * 1000, (y + 1400) * 1000)
        keys.append(k); lats.append(round(lat, 4)); lons.append(round(lon, 4))
    values, prec, cloud, failed = {}, {}, {}, 0
    rain_p, wind, uv, pm25 = {}, {}, {}, {}
    for i in range(0, len(keys), BATCH):
        try:
            blocks = fetch_batch(lats[i:i + BATCH], lons[i:i + BATCH])
        except Exception as e:
            failed += 1
            print(f"배치 {i} 실패: {e}", file=sys.stderr)
            time.sleep(2)
            continue
        for k, b in zip(keys[i:i + BATCH], blocks):
            t = today_stat(b, today, "temperature_2m", "mean")
            if t is not None:
                values[k] = round(t, 1)
            pr = today_stat(b, today, "precipitation", "sum")
            if pr is not None:
                prec[k] = round(pr, 1)
            cl = today_stat(b, today, "cloud_cover", "mean")
            if cl is not None:
                cloud[k] = round(cl, 0)
            for dst, var, how, nd in ((rain_p, "precipitation_probability", "mean", 0),
                                      (wind, "wind_speed_10m", "mean", 1),
                                      (uv, "uv_index", "max", 1)):
                v = today_stat(b, today, var, how)
                if v is not None:
                    dst[k] = round(v, nd)
        time.sleep(0.5)
    # 미세먼지(PM2.5): 대기질 API, 실패해도 기상 값은 저장
    for i in range(0, len(keys), BATCH):
        try:
            for k, b in zip(keys[i:i + BATCH], fetch_aq(lats[i:i + BATCH], lons[i:i + BATCH])):
                v = today_stat(b, today, "pm2_5", "mean")
                if v is not None:
                    pm25[k] = round(v, 1)
        except Exception as e:
            print(f"미세먼지 배치 {i} 실패: {e}", file=sys.stderr)
        time.sleep(0.5)
    if len(values) < len(keys) * 0.9:
        print(f"수집 {len(values)}/{len(keys)} → 기존 파일 유지", file=sys.stderr)
        return 1
    OUT.write_text(json.dumps({"updated": datetime.now(KST).isoformat(), "forecast_date": today,
                               "source": "Open-Meteo (CC BY 4.0)", "values": values,
                               "fcst_prec": prec, "fcst_cloud": cloud,
                               "fcst_rainp": rain_p, "fcst_wind": wind, "fcst_uv": uv, "fcst_pm25": pm25,
                               "failed_batches": failed}, ensure_ascii=False, indent=1), encoding="utf-8")
    vs = m.setdefault("stats", {}).setdefault("values", {})
    vs["fcst_temp"] = values; vs["fcst_prec"] = prec; vs["fcst_cloud"] = cloud
    vs["fcst_rainp"] = rain_p; vs["fcst_wind"] = wind; vs["fcst_uv"] = uv; vs["fcst_pm25"] = pm25
    MAP.write_text(json.dumps(m, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"시군구 {len(values)}개 저장 (실패 배치 {failed})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
