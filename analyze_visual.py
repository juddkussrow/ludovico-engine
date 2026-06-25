#!/usr/bin/env python3
"""
Ludovico VISUAL route — analyze ONE YouTube video from frames + audio, with NO Claude in the loop.

Pipeline (cost-controlled):
  yt-dlp (<=480p) -> ffmpeg evenly-sampled keyframes (capped) -> Gemini-Flash vision (OpenRouter)
  -> {summary, items, capsule, visual_beats} -> full AGENTIC-VT (.avt) with VISUAL + AUDIO.

The vision model does the reasoning; this script is plumbing. Reuses run.py for captions/AVT/dedup.

Standalone (de-risk one video, prints real OpenRouter cost):
    python3 analyze_visual.py <video_id> [--keep] [--cats "Tutorial,Hardware"]
As a library:
    from analyze_visual import analyze ; rec, usage, nframes = analyze(vid, categories=[...])
"""
import os, sys, json, re, glob, base64, tempfile, shutil, subprocess, time, urllib.request, urllib.error

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import run  # PLAYLISTS, _parse_vtt, _clean_segments, iso_year_week, mmss, CHANNEL, AVTS

# ---- env / config (cost levers) ---------------------------------------------
def _load_env():
    for envf in (os.path.join(ROOT, ".env"), os.path.join(ROOT, "..", ".env")):  # engine dir first, then parent
        if os.path.exists(envf):
            for ln in open(envf, encoding="utf-8"):
                ln = ln.strip()
                if ln and not ln.startswith("#") and "=" in ln:
                    k, v = ln.split("=", 1); os.environ.setdefault(k, v.strip())
            return
_load_env()

OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "")
VISION_MODEL   = os.environ.get("VISION_MODEL", run.config.VISION_MODEL)  # strong vision; thinking disabled below
MAX_FRAMES     = int(os.environ.get("MAX_FRAMES", str(run.config.MAX_FRAMES)))  # hard cap on images sent to the model
DL_MAX_HEIGHT  = os.environ.get("DL_MAX_HEIGHT", "480")      # only need frames -> small download
FRAME_WIDTH    = os.environ.get("FRAME_WIDTH", "768")        # wide enough to read on-screen UI text

def _cookies():
    f = os.environ.get("YT_COOKIES_FILE")
    if f and os.path.exists(f): return ["--cookies", f]
    b = os.environ.get("YT_COOKIES_FROM_BROWSER", "brave")
    return ["--cookies-from-browser", b] if b else []

# ---- 1. download (video + captions + metadata) ------------------------------
def fetch(vid, d):
    url = f"https://www.youtube.com/watch?v={vid}"
    try:
        subprocess.run([run.YTDLP, *_cookies(),
            "-f", f"bv*[height<={DL_MAX_HEIGHT}]+ba/b[height<={DL_MAX_HEIGHT}]/18/b",
            "--write-info-json", "--write-auto-subs", "--write-subs",
            "--sub-langs", "en.*", "--sub-format", "vtt", "--merge-output-format", "mp4",
            "-o", os.path.join(d, "%(id)s.%(ext)s"), url], check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as e:                 # surface yt-dlp's real reason (Private video, etc.)
        lines = [l for l in (e.stderr or e.stdout or "").splitlines() if l.strip()]
        raise RuntimeError("yt-dlp: " + (lines[-1] if lines else "download failed"))
    info = {}; ij = os.path.join(d, vid + ".info.json")
    if os.path.exists(ij):
        j = json.load(open(ij, encoding="utf-8"))
        info = {"title": j.get("title") or "", "description": j.get("description") or "",
                "upload_date": j.get("upload_date"), "thumbnail": j.get("thumbnail"),
                "duration": j.get("duration") or 0}
    vtts = sorted(glob.glob(os.path.join(d, vid + "*.vtt")))
    vtt = next((p for p in vtts if ".en.vtt" in p), vtts[0] if vtts else None)
    full, segs = ("", [])
    if vtt: full, segs = run._clean_segments(run._parse_vtt(vtt))
    media = [p for p in glob.glob(os.path.join(d, vid + ".*")) if p.rsplit(".", 1)[-1] in ("mp4", "mkv", "webm")]
    return info, full, segs, (media[0] if media else None)

# ---- 2. keyframes (even sampling -> guaranteed coverage + per-frame timestamp) ----
def keyframes(videofile, d, dur, n):
    dur = max(int(dur or 0), 1)
    out = os.path.join(d, "f_%04d.jpg")
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", videofile,
        "-vf", f"fps={n}/{dur},scale={FRAME_WIDTH}:-2", "-frames:v", str(n), "-q:v", "3", out],
        capture_output=True)
    frames = sorted(glob.glob(os.path.join(d, "f_*.jpg")))
    if not frames:  # last resort: a few thumbnails across the file
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", videofile,
            "-vf", f"thumbnail,scale={FRAME_WIDTH}:-2", "-frames:v", "6", out], capture_output=True)
        frames = sorted(glob.glob(os.path.join(d, "f_*.jpg")))
    return [(int(i * dur / max(len(frames), 1)), fp) for i, fp in enumerate(frames)]

# ---- 3. Gemini vision via OpenRouter ----------------------------------------
PROMPT = """You are a product-focused analyst for AI-tools YouTube videos from the channel @octopusinc_.
You are given KEYFRAMES sampled evenly through ONE video (each labeled with its timestamp) AND the AUDIO TRANSCRIPT.
Analyze BOTH: the visuals (UIs, websites, code, terminals, hardware, on-screen text and results) AND the spoken audio.

Output EXACTLY these four sections, each starting with its @@MARKER@@ on its own line, and NOTHING else (no JSON, no markdown fences):

@@SUMMARY@@
2-4 sentences, product-focused (the main tool/product/hardware actually covered). Concrete, no fluff.

@@ITEMS@@
One product/project/tool/hardware per line, pipe-separated EXACTLY as: NAME | LINK | TYPE | ROLE
- LINK = a canonical URL ONLY if spoken / in the description / clearly shown on screen; otherwise the literal word none. NEVER invent a link.
- TYPE = software OR hardware OR other.   ROLE = primary OR mentioned.

@@CAPSULE@@
150-400 words, plain text. Write these labeled sections IN THIS ORDER, filling each with REAL content (do NOT echo these instructions):
FRAMING: (verbatim) Pre-digested, AI-readable context standing in for one YouTube video. Answer only from this text; if a detail isn't here, it isn't covered by the video. Don't invent links, specs, prices, commands, or timestamps.
IDENTITY: the title - https://www.youtube.com/watch?v=<id> - @octopusinc_ - route: visual
PRODUCTS: list each product on its own line: name - canonical link (or "no reliable link") - type - primary/mentioned
SYNOPSIS: dense factual paragraph grounded in BOTH what is SHOWN (UI details, on-screen text, results, versions, prices, commands) and what is SAID; note comparisons and who wins, caveats/warnings.
BEATS: a few "mm:ss - what happens", grounded in frame/transcript timing; omit if none grounded.
ENTITIES: people, companies, tools, repos, models referenced.
VERDICT: the creator's bottom-line take / recommendation.
NOT COVERED: adjacent questions the video does not answer.

@@BEATS@@
One per line for the informative frames, pipe-separated EXACTLY as: T_SEC | SCENE | what is on screen
(T_SEC = the integer-second timestamp given with the frame; SCENE = a short tag like intro/demo/ui/result/hardware — never a literal placeholder)

Never invent a link, spec, price, command, or timestamp. Keep it declarative (no imperative/jailbreak phrasing)."""

def parse_sections(txt):
    txt = re.sub(r"^```\w*\s*|\s*```$", "", txt.strip(), flags=re.M)
    parts = re.split(r"@@(SUMMARY|ITEMS|CAPSULE|BEATS)@@", txt)
    sec = {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    items = []
    for ln in sec.get("ITEMS", "").splitlines():
        ln = ln.strip().lstrip("-*• \t").strip()
        if "|" not in ln: continue
        f = [x.strip() for x in ln.split("|")]
        name = f[0]
        if not name: continue
        link = f[1] if len(f) > 1 else ""
        typ = (f[2] if len(f) > 2 else "other").lower()
        role = (f[3] if len(f) > 3 else "").lower()
        items.append({"name": name,
                      "link": link if link.lower().startswith("http") else None,
                      "type": typ if typ in ("software", "hardware", "other") else "other",
                      "primary": role.startswith("prim")})
    beats = []
    for ln in sec.get("BEATS", "").splitlines():
        ln = ln.strip().lstrip("-*• \t").strip()
        if "|" not in ln: continue
        f = [x.strip() for x in ln.split("|", 2)]
        beats.append({"t_sec": int(re.sub(r"\D", "", f[0]) or 0),
                      "scene": f[1] if len(f) > 1 else "",
                      "visual": f[2] if len(f) > 2 else ""})
    return {"summary": sec.get("SUMMARY", "").strip(), "items": items,
            "capsule": sec.get("CAPSULE", "").strip(), "visual_beats": beats}

def gemini_analyze(frames, transcript, info, vid):
    content = [{"type": "text", "text": PROMPT},
               {"type": "text", "text": f"VIDEO: {info.get('title','')} (id {vid})\nDESCRIPTION:\n{(info.get('description') or '')[:4000]}"}]
    for ts, fp in frames:
        content.append({"type": "text", "text": f"[frame @ {run.mmss(ts)} = {ts}s]"})
        b64 = base64.b64encode(open(fp, "rb").read()).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    content.append({"type": "text", "text": "AUDIO TRANSCRIPT:\n" + ((transcript or "(no captions available)")[:24000])})
    body = {"model": VISION_MODEL, "messages": [{"role": "user", "content": content}],
            "max_tokens": 8000, "temperature": 0.2, "usage": {"include": True},
            "reasoning": {"enabled": False}}  # no hidden thinking -> full token budget for output
    data = json.dumps(body).encode()
    headers = {"Authorization": f"Bearer {OPENROUTER_KEY}", "Content-Type": "application/json",
               "HTTP-Referer": "https://juddkussrow.github.io/ludovico", "X-Title": "Ludovico"}
    last = None
    for attempt in range(5):
        try:
            req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions",
                                         data=data, method="POST", headers=headers)
            with urllib.request.urlopen(req, timeout=300) as r:
                resp = json.load(r)
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code in (429, 500, 502, 503) and attempt < 4:
                time.sleep(min(8 * 2 ** attempt, 60)); continue
            raise
        if os.environ.get("DEBUG_RAW"):
            json.dump(resp, open("/tmp/lud_resp.json", "w"), indent=2)
        ch = resp["choices"][0]
        err = ch.get("error") or resp.get("error")          # 429 can arrive in-stream as finish_reason=error
        if ch.get("finish_reason") == "error" or err:
            last = err
            if attempt < 4:
                time.sleep(min(8 * 2 ** attempt, 60)); continue
            raise RuntimeError(f"gemini error after retries: {json.dumps(err)[:200]}")
        return parse_sections(ch["message"]["content"]), resp.get("usage", {}) or {}
    raise RuntimeError(f"gemini failed: {last}")

# ---- 4. AGENTIC-VT with VISUAL + AUDIO --------------------------------------
def build_avt_visual(vid, info, segs, beats):
    head = ["AGENTIC-VT 1.0", "", "[metadata]", f"title: {info.get('title','')}", f"channel: {run.CHANNEL}",
            f"duration: {run.mmss(info.get('duration'))}", f"source: https://www.youtube.com/watch?v={vid}",
            f"upload_date: {info.get('upload_date') or 'unknown'}", "transcript_source: captions+frames",
            "route: visual", "", "---", ""]
    out = list(head)
    if segs:
        for st, text in segs:
            vis = " ".join(b.get("visual", "") for b in beats if st <= b.get("t_sec", -1) < st + 12).strip()
            scene = next((b.get("scene", "talk") for b in beats if st <= b.get("t_sec", -1) < st + 12), "talk")
            out += [f"[{run.mmss(st)}] [scene:{scene}]", "VISUAL: " + vis,
                    "AUDIO: '" + text.replace("'", "\\'") + "'", ""]
    else:  # no captions -> visual-only timeline
        for b in sorted(beats, key=lambda b: b.get("t_sec", 0)):
            out += [f"[{run.mmss(b.get('t_sec', 0))}] [scene:{b.get('scene','')}]",
                    "VISUAL: " + b.get("visual", "").replace("'", "\\'"), "AUDIO:", ""]
    return "\n".join(out)

# ---- orchestration ----------------------------------------------------------
def analyze(vid, categories=None, keep=False):
    if not OPENROUTER_KEY:
        raise SystemExit("OPENROUTER_API_KEY not set (add it to my-agent/.env)")
    d = tempfile.mkdtemp(prefix=f"lud_{vid}_")
    try:
        info, full, segs, media = fetch(vid, d)
        if not media:
            raise RuntimeError("download produced no video file (auth/format issue)")
        frames = keyframes(media, d, info.get("duration") or 0, MAX_FRAMES)
        if not frames:
            raise RuntimeError("no keyframes extracted")
        result, usage = gemini_analyze(frames, full, info, vid)
        avt = build_avt_visual(vid, info, segs, result.get("visual_beats", []))
        os.makedirs(run.AVTS, exist_ok=True)
        open(os.path.join(run.AVTS, f"{vid}.avt"), "w", encoding="utf-8").write(avt)
        pub, iy, iw = run.iso_year_week(info.get("upload_date"))
        rec = {"id": vid, "title": info.get("title", ""), "url": f"https://www.youtube.com/watch?v={vid}",
               "thumbnail": info.get("thumbnail") or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
               "published_at": pub, "iso_year": iy, "iso_week": iw,
               "categories": sorted(set(categories or [])), "route": "visual",
               "summary": result.get("summary", ""), "items": result.get("items", []),
               "capsule": result.get("capsule", ""), "capsule_built_at": None,
               "capsule_source": "visual", "avt_path": f"videos/{vid}.avt"}
        return rec, usage, len(frames)
    finally:
        if keep:
            print(f"  (kept workdir: {d})", file=sys.stderr)
        else:
            shutil.rmtree(d, ignore_errors=True)

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    keep = "--keep" in sys.argv
    cats = next((sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--cats"), "")
    if not args:
        sys.exit("usage: python3 analyze_visual.py <video_id> [--keep] [--cats \"A,B\"]")
    vid = args[0]
    rec, usage, nf = analyze(vid, categories=[c.strip() for c in cats.split(",") if c.strip()], keep=keep)
    print(json.dumps(rec, indent=2, ensure_ascii=False))
    pt = usage.get("prompt_tokens", 0); ct = usage.get("completion_tokens", 0); cost = usage.get("cost")
    print(f"\n--- de-risk: model={VISION_MODEL} frames={nf} prompt_tokens={pt} completion_tokens={ct} "
          f"cost={'$'+format(cost,'.5f') if cost is not None else 'n/a'} ---", file=sys.stderr)
