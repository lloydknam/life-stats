#!/usr/bin/env python3
"""Keep hexmap stats catalogue and values in sync with the Life Index data."""
import json, pathlib, datetime
ROOT=pathlib.Path(__file__).resolve().parent.parent
src=json.loads((ROOT/"data"/"data.json").read_text(encoding="utf-8"))
p=ROOT/"hexmap"/"data"/"map.json"
dst=json.loads(p.read_text(encoding="utf-8"))
st=dst.setdefault("stats",{})
st["themes"]=src.get("themes",[])
st["values"]=src.get("values",{})
st["sidoValues"]=src.get("sidoValues",{})
st["population"]=src.get("population",st.get("population",{}))
st["series"]=src.get("series",{})
st["updated"]=src.get("meta",{}).get("updated",datetime.date.today().isoformat())
p.write_text(json.dumps(dst,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
print("synced themes",len(st["themes"]),"indicators",sum(len(t.get("indicators",[])) for t in st["themes"]))
