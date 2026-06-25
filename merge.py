#!/usr/bin/env python3
"""Merge extraction-workflow output into data.json (extraction {id,summary,items,capsule} + staged input metadata).
Usage: python3 merge.py <workflow-output-file.json>"""
import json, os, sys, glob

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "out"); INPUTS = os.path.join(OUT, "inputs"); AVTS = os.path.join(OUT, "avt")
DATA = os.path.join(OUT, "data.json")
import run  # for PLAYLISTS

out = json.load(open(sys.argv[1], encoding="utf-8"))
res = out.get("result", out)
videos = res.get("videos", [])
ext = {v["id"]: v for v in videos if v.get("id") and v.get("capsule")}
print(f"extraction results with capsules: {len(ext)}")

d = json.load(open(DATA, encoding="utf-8")) if os.path.exists(DATA) else {"channel": "@octopusinc_"}
d.setdefault("videos", {})
n = miss = 0
for f in glob.glob(os.path.join(INPUTS, "*.json")):
    inp = json.load(open(f, encoding="utf-8")); vid = inp["id"]
    e = ext.get(vid)
    if not e:
        miss += 1; continue
    avt = os.path.exists(os.path.join(AVTS, f"{vid}.avt"))
    d["videos"][vid] = {
        "id": vid, "title": inp["title"], "url": f"https://www.youtube.com/watch?v={vid}",
        "thumbnail": inp["thumbnail"], "published_at": inp["published_at"],
        "iso_year": inp["iso_year"], "iso_week": inp["iso_week"],
        "categories": inp["categories"], "route": "text",
        "summary": e["summary"], "items": e["items"], "capsule": e["capsule"],
        "capsule_built_at": None,
        "capsule_source": "text" if inp.get("transcript") else "text-desc",
        "avt_path": f"videos/{vid}.avt" if avt else None}
    n += 1
d["playlists"] = [{"name": nm, "id": pid} for nm, pid in run.PLAYLISTS.items()]
d["channel"] = "@octopusinc_"
json.dump(d, open(DATA, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
print(f"merged {n} videos (missing-from-extraction: {miss}) | total in data.json: {len(d['videos'])}")
