#!/usr/bin/env python3
"""Keep hexmap stats catalogue and values in sync with the Life Index data."""
import json, pathlib, datetime
ROOT=pathlib.Path(__file__).resolve().parent.parent
src=json.loads((ROOT/"data"/"data.json").read_text(encoding="utf-8"))
p=ROOT/"hexmap"/"data"/"map.json"
dst=json.loads(p.read_text(encoding="utf-8"))
st=dst.setdefault("stats",{})
# 예보 기온(Open-Meteo)은 data.json이 아닌 별도 파일에서 오므로 덮어쓰지 않도록 보존
fc=ROOT/"data"/"forecast_temp.json"
FC_KEYS={"values":"fcst_temp","fcst_prec":"fcst_prec","fcst_cloud":"fcst_cloud","fcst_rainp":"fcst_rainp","fcst_wind":"fcst_wind","fcst_uv":"fcst_uv","fcst_pm25":"fcst_pm25"}
fcst_saved={k:st.get("values",{}).get(v) for k,v in FC_KEYS.items()}
if fc.exists():
    fd=json.loads(fc.read_text(encoding="utf-8"))
    fcst_saved={k:fd.get(k) if k!="values" else fd.get("values") for k in FC_KEYS}
st["themes"]=src.get("themes",[])
st["values"]=src.get("values",{})
for k,v in FC_KEYS.items():
    if fcst_saved.get(k):
        st["values"][v]=fcst_saved[k]
st["sidoValues"]=src.get("sidoValues",{})
st["population"]=src.get("population",st.get("population",{}))
st["series"]=src.get("series",{})
st["updated"]=src.get("meta",{}).get("updated",datetime.date.today().isoformat())
p.write_text(json.dumps(dst,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
print("synced themes",len(st["themes"]),"indicators",sum(len(t.get("indicators",[])) for t in st["themes"]))
