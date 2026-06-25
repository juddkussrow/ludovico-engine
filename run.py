#!/usr/bin/env python3
"""
Ludovico backlog pipeline — bootstrap the data store from existing @octopusinc_ videos.

Phases (resumable; each is safe to re-run):
  fetch    list playlists, pull transcript (youtube-transcript-api) + metadata (yt-dlp),
           build the programmatic .avt, stage per-video extraction inputs.   [FREE — no API]
  extract  for each unseen video, call Haiku (cheap) -> {summary, items, capsule};
           merge into data.json. Skips videos already digested.              [API credits]
  build    (re)derive catalogue + capsules.txt + llms.txt + llms-full.txt from data.json.

Usage:  python3 run.py fetch [Tutorial ...]
        python3 run.py extract
        python3 run.py build

Cost lever: extraction is the only paid step, on claude-haiku-4-5, one stateless call
per video (no context accumulation), shared instructions prompt-cached across the run.
"""
import sys, os, json, re, subprocess, datetime, time

ROOT = os.path.dirname(os.path.abspath(__file__))          # .../my-agent/backlog
OUT  = os.path.join(ROOT, "out")
INPUTS = os.path.join(OUT, "inputs")                        # per-video staged extraction input
AVTS   = os.path.join(OUT, "avt")
DATA   = os.path.join(OUT, "data.json")
for d in (OUT, INPUTS, AVTS): os.makedirs(d, exist_ok=True)

import config                               # profile config (channel, repo, yt-dlp path, playlists)
MODEL = "claude-haiku-4-5"
BROWSER = "brave"                          # browser whose cookies authenticate yt-dlp (bypasses IP block + PO-token gate)
COOKIES = ["--cookies-from-browser", BROWSER]
YTDLP = config.YTDLP                        # modern yt-dlp (brew); the pip-3.9 copy 403s on downloads
CHANNEL = config.CHANNEL
_instr_p = os.path.join(ROOT, "extract-instructions.md")
INSTR = open(_instr_p, encoding="utf-8").read() if os.path.exists(_instr_p) else ""

# name -> playlist id (all 14 channel playlists)
PLAYLISTS = {
    "Tutorial":  "PLYDvFyZoouwYSYnVYW1I-WWrMt8VoMsS5",
    "Bio Gen":   "PLYDvFyZoouwbz20GRLqfAh6guy0_nLBjF",
    "Long Form": "PLYDvFyZoouwbXNvcuG384W959qVMlL_gq",
    "Up Next":   "PLYDvFyZoouwaetZg03QAQoaD0tKEmPaTB",
    "Favorites": "PLYDvFyZoouwbv8np6X1qViIMPxe1RQqNt",
    "Hardware":  "PLYDvFyZoouwbNOGHT0Ia5benQQYiZHpyW",
    "Story":     "PLYDvFyZoouwbyDApHNqyW_O0fVbC6GxzZ",
    "Music Gen": "PLYDvFyZoouwa9ez_tJN7rAcO9BP4N0I_t",
    "ListAssist":"PLYDvFyZoouwb6wIYffc-lcpjM0fYHdZBZ",
    "Voice Gen": "PLYDvFyZoouwbhHhsnkqG3PUdQgm01Gvhd",
    "DevOps":    "PLYDvFyZoouwaGsyXqT-FG_EQUXU-ei6v-",
    "Code Gen":  "PLYDvFyZoouwb7GHvzcw9xIY-6CGxyz9QW",
    "Video Gen": "PLYDvFyZoouwY0SlBX0zgz0JzPStiNqBw7",
    "Image Gen": "PLYDvFyZoouwY1eiHvoAcm6xFrpMvwMtVQ",
}

def sh(args):
    return subprocess.run(args, capture_output=True, text=True)

def load_data():
    if os.path.exists(DATA):
        return json.load(open(DATA, encoding="utf-8"))
    return {"channel": CHANNEL, "generated_at": None, "playlists": [], "videos": {}, "catalogue": []}

def save_data(d):
    json.dump(d, open(DATA, "w", encoding="utf-8"), indent=2, ensure_ascii=False)

def iso_year_week(upload_date):
    # upload_date is 'YYYYMMDD' from yt-dlp; fall back to (None, None)
    if upload_date and len(upload_date) == 8 and upload_date.isdigit():
        y, m, dd = int(upload_date[:4]), int(upload_date[4:6]), int(upload_date[6:8])
        iso = datetime.date(y, m, dd).isocalendar()
        return f"{y:04d}-{m:02d}-{dd:02d}", iso[0], iso[1]
    return None, None, None

# ---- fetch -------------------------------------------------------------------
def list_playlist(pid):
    r = sh([YTDLP, "--flat-playlist", "--dump-json",
            f"https://www.youtube.com/playlist?list={pid}"])
    out = []
    for line in r.stdout.splitlines():
        line = line.strip()
        if not line: continue
        try:
            j = json.loads(line); out.append((j["id"], j.get("title") or ""))
        except Exception:
            pass
    return out

def _parse_vtt(path):
    cues = []
    for blk in re.split(r"\n\n+", open(path, encoding="utf-8", errors="replace").read()):
        m = re.search(r"(\d\d):(\d\d):(\d\d)\.\d\d\d\s*-->", blk)
        if not m: continue
        st = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        lines = blk.split("\n"); ti = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if ti is None: continue
        t = re.sub(r"<[^>]+>", "", " ".join(lines[ti + 1:])); t = re.sub(r"\s+", " ", t).strip()
        if t: cues.append((st, t))
    return cues

def _clean_segments(cues, SEG=12):
    """Word-level overlap dedup of rolling captions -> (full_text, [(start,text)] ~12s segments)."""
    words, seg, segstart, out = [], [], None, []
    for st, t in cues:
        cw = t.split(); k = min(len(cw), len(words)); ov = 0
        for j in range(k, 0, -1):
            if words[-j:] == cw[:j]: ov = j; break
        new = cw[ov:]
        if not new: continue
        words.extend(new)
        if segstart is None: segstart = st
        seg.extend(new)
        if st - segstart >= SEG: out.append((segstart, " ".join(seg))); seg, segstart = [], st
    if seg: out.append((segstart or 0, " ".join(seg)))
    return " ".join(words), out

def fetch_one(vid):
    """One cookie-authed yt-dlp call -> (meta, full_transcript, segments). Captions via the browser session."""
    import tempfile, glob, shutil as _sh
    d = tempfile.mkdtemp()
    sh([YTDLP, *COOKIES, "--skip-download", "--write-info-json",
        "--write-auto-subs", "--write-subs", "--sub-langs", "en.*", "--sub-format", "vtt",
        "-o", os.path.join(d, vid), f"https://www.youtube.com/watch?v={vid}"])
    meta = {}
    ij = os.path.join(d, vid + ".info.json")
    if os.path.exists(ij):
        j = json.load(open(ij, encoding="utf-8"))
        meta = {"title": j.get("title") or "", "description": j.get("description") or "",
                "upload_date": j.get("upload_date"), "thumbnail": j.get("thumbnail")}
    vtts = sorted(glob.glob(os.path.join(d, vid + "*.vtt")))
    vtt = next((p for p in vtts if ".en.vtt" in p), vtts[0] if vtts else None)
    full, segs = ("", [])
    if vtt: full, segs = _clean_segments(_parse_vtt(vtt))
    _sh.rmtree(d, ignore_errors=True)
    return meta, full, segs

def mmss(sec):
    sec = int(sec or 0); return f"{sec//60:02d}:{sec%60:02d}"

def build_avt(vid, title, upload_date, segs):
    """Programmatic AGENTIC-VT 1.0 from caption segments — no LLM. VISUAL/FRAME empty (text route)."""
    lines = ["AGENTIC-VT 1.0", "", "[metadata]", f"title: {title}", f"channel: {CHANNEL}",
             f"source: https://www.youtube.com/watch?v={vid}", f"upload_date: {upload_date or 'unknown'}",
             "transcript_source: captions", "route: text", "", "---", ""]
    for st, t in segs:
        lines += [f"[{mmss(st)}] [scene:talk]", "VISUAL:", "AUDIO: '" + t.replace("'", "\\'") + "'", ""]
    return "\n".join(lines)

def cmd_fetch(args):
    names = args or list(PLAYLISTS)
    data = load_data()
    seen = {}  # vid -> set(categories) already known
    for v, meta in data["videos"].items():
        seen[v] = set(meta.get("categories", []))
    pl_meta = {p["name"]: p for p in data.get("playlists", [])}
    staged = ok = miss = dup = 0
    for name in names:
        pid = PLAYLISTS[name]; pl_meta[name] = {"name": name, "id": pid}
        vids = list_playlist(pid)
        print(f"[{name}] {len(vids)} videos")
        for vid, title in vids:
            # dedup: video already digested -> just merge category, skip refetch
            if vid in data["videos"]:
                cats = set(data["videos"][vid].get("categories", []))
                if name not in cats:
                    cats.add(name); data["videos"][vid]["categories"] = sorted(cats); dup += 1
                continue
            ip = os.path.join(INPUTS, f"{vid}.json")
            if os.path.exists(ip):  # staged already (resumable)
                inp = json.load(open(ip, encoding="utf-8"))
                if name not in inp["categories"]:
                    inp["categories"].append(name); json.dump(inp, open(ip, "w"), ensure_ascii=False)
                staged += 1; continue
            meta, full, segs = fetch_one(vid)
            time.sleep(2)  # pace external requests — never burst (avoids YouTube IP flags)
            if not full:
                miss += 1; print(f"  - {vid} no captions ({title[:40]})")
            pub, iy, iw = iso_year_week(meta.get("upload_date"))
            inp = {"id": vid, "title": meta.get("title") or title, "categories": [name],
                   "thumbnail": meta.get("thumbnail") or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                   "published_at": pub, "iso_year": iy, "iso_week": iw,
                   "description": meta.get("description") or "", "transcript": full}
            json.dump(inp, open(ip, "w", encoding="utf-8"), ensure_ascii=False)
            if segs:
                open(os.path.join(AVTS, f"{vid}.avt"), "w", encoding="utf-8").write(
                    build_avt(vid, inp["title"], meta.get("upload_date"), segs))
            staged += 1; ok += 1
    data["playlists"] = list(pl_meta.values())
    save_data(data)
    print(f"\nstaged={staged} (transcripts ok={ok}, missing={miss}), merged-dups={dup}")
    print(f"inputs dir: {INPUTS}  | next: python3 run.py extract")

# ---- extract (paid: Haiku, one stateless call per video) ---------------------
SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["summary", "items", "capsule"],
          "properties": {
              "summary": {"type": "string"},
              "items": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                        "required": ["name", "link", "type", "primary"],
                        "properties": {"name": {"type": "string"},
                                       "link": {"type": ["string", "null"]},
                                       "type": {"type": "string", "enum": ["software", "hardware", "other"]},
                                       "primary": {"type": "boolean"}}}},
              "capsule": {"type": "string"}}}

def cmd_extract(args):
    import anthropic
    limit = int(args[0]) if args else None        # optional: extract only N (for a cheap test)
    envf = os.path.join(ROOT, "..", ".env")
    if os.path.exists(envf):
        for ln in open(envf):
            if ln.startswith("ANTHROPIC_API_KEY="):
                os.environ["ANTHROPIC_API_KEY"] = ln.split("=", 1)[1].strip()
    client = anthropic.Anthropic()
    data = load_data()
    todo = [f[:-5] for f in sorted(os.listdir(INPUTS))
            if not (f[:-5] in data["videos"] and data["videos"][f[:-5]].get("capsule"))]
    if limit:
        todo = todo[:limit]
    print(f"to extract: {len(todo)} (model {MODEL})")
    sys_blocks = [{"type": "text", "text": INSTR, "cache_control": {"type": "ephemeral"}}]
    tin = tout = tcr = tcw = 0
    for i, vid in enumerate(todo, 1):
        inp = json.load(open(os.path.join(INPUTS, f"{vid}.json"), encoding="utf-8"))
        user = (f"VIDEO ID: {vid}\nTITLE: {inp['title']}\nCATEGORIES: {', '.join(inp['categories'])}\n\n"
                f"DESCRIPTION:\n{inp['description']}\n\nTRANSCRIPT:\n{inp['transcript'] or '(no transcript available — digest from title + description)'}\n")
        try:
            r = client.messages.create(model=MODEL, max_tokens=1500, system=sys_blocks,
                                       messages=[{"role": "user", "content": user}])
            txt = next(b.text for b in r.content if b.type == "text").strip()
            txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.M).strip()  # strip fences
            s = txt.find("{")
            obj, _ = json.JSONDecoder().raw_decode(txt[s:] if s >= 0 else txt)     # tolerate trailing text
            u = r.usage
            tin += u.input_tokens; tout += u.output_tokens
            tcr += getattr(u, "cache_read_input_tokens", 0) or 0
            tcw += getattr(u, "cache_creation_input_tokens", 0) or 0
        except Exception as e:
            print(f"  ! {vid} FAILED: {str(e)[:160]}"); continue
        data["videos"][vid] = {"id": vid, "title": inp["title"], "url": f"https://www.youtube.com/watch?v={vid}",
                               "thumbnail": inp["thumbnail"], "published_at": inp["published_at"],
                               "iso_year": inp["iso_year"], "iso_week": inp["iso_week"],
                               "categories": inp["categories"], "route": "text",
                               "summary": obj["summary"], "items": obj["items"],
                               "capsule": obj["capsule"], "capsule_built_at": None,
                               "capsule_source": "text", "avt_path": f"videos/{vid}.avt"}
        if i % 10 == 0 or i == len(todo):
            save_data(data); print(f"  …{i}/{len(todo)} done")
        time.sleep(0.4)   # gentle pacing
    save_data(data)
    # Haiku 4.5: $1/M in · $5/M out · cache read $0.10/M · cache write $1.25/M
    cost = tin*1e-6 + tout*5e-6 + tcr*0.10e-6 + tcw*1.25e-6
    print(f"\nextracted {len(todo)} | tokens in={tin} out={tout} cache_read={tcr} cache_write={tcw} | ~${cost:.4f}")
    print(f"data.json videos: {len(data['videos'])}  | next: python3 run.py build")

# ---- build (free: derive catalogue + companion text files) -------------------
def cmd_build(args):
    from collections import Counter
    data = load_data()
    # normalize stored item links: valid only if an http(s) URL ("no reliable link" / junk -> None)
    for v in data["videos"].values():
        for it in v.get("items", []):
            l = (it.get("link") or "").strip()
            it["link"] = l if l.lower().startswith(("http://", "https://")) else None
    # catalogue deduped by normalized item name (collapses ComfyUI x99 -> one row, best link wins)
    cat = {}
    for vid, v in data["videos"].items():
        for it in v.get("items", []):
            name = it["name"].strip()
            c = cat.setdefault(name.lower(), {"name": name, "links": Counter(), "types": Counter(),
                                              "categories": set(), "video_ids": set()})
            if it.get("link"): c["links"][it["link"]] += 1
            c["types"][it.get("type", "other")] += 1
            c["categories"].update(v.get("categories", [])); c["video_ids"].add(vid)
    data["catalogue"] = [{"name": c["name"],
                          "link": (c["links"].most_common(1)[0][0] if c["links"] else None),
                          "type": c["types"].most_common(1)[0][0],
                          "categories": sorted(c["categories"]), "video_ids": sorted(c["video_ids"])}
                         for c in cat.values()]
    data["generated_at"] = "PENDING"  # stamp at publish time (no Date.now in core)
    save_data(data)
    caps = "\n\n".join(f"=== CAPSULE id={v} ===\n{m['capsule']}" for v, m in data["videos"].items() if m.get("capsule"))
    open(os.path.join(OUT, "capsules.txt"), "w", encoding="utf-8").write(caps)
    open(os.path.join(OUT, "llms-full.txt"), "w", encoding="utf-8").write(
        f"# Ludovico — full video capsules ({CHANNEL})\n\n> One section per video; answer only from each capsule.\n\n" +
        "\n\n---\n\n".join(f"## {m['title']}\n{v} · {m['url']}\n\n{m['capsule']}" for v, m in data["videos"].items() if m.get("capsule")))
    print(f"catalogue items: {len(data['catalogue'])} | capsules.txt + llms-full.txt written to {OUT}")

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "fetch"
    rest = sys.argv[2:]
    {"fetch": cmd_fetch, "extract": cmd_extract, "build": cmd_build}[cmd](rest)
