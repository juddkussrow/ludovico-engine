#!/usr/bin/env python3
"""Single source of profile config for the Ludovico engine. Edit config.json (or set LUDOVICO_CONFIG).

A new profile needs only `channel` + `site_repo` in config.json — playlists are auto-discovered
from the channel handle. Pin them in `playlists` ({name: id}) to override discovery.
"""
import json, os, subprocess

ROOT = os.path.dirname(os.path.abspath(__file__))
_PATH = os.environ.get("LUDOVICO_CONFIG", os.path.join(ROOT, "config.json"))
_cfg = json.load(open(_PATH, encoding="utf-8")) if os.path.exists(_PATH) else {}

CHANNEL       = _cfg.get("channel", "@octopusinc_")          # the "profile" — the only required input
SITE_REPO     = _cfg.get("site_repo", "juddkussrow/ludovico")  # owner/name of the GitHub Pages output repo
SITE_TITLE    = _cfg.get("site_title", "Ludovico")
VISION_MODEL  = _cfg.get("vision_model", "google/gemini-2.5-flash")
MAX_FRAMES    = int(_cfg.get("max_frames", 20))
MAX_NEW       = int(_cfg.get("max_new_per_run", 25))
SCHEDULE_HOUR = int(_cfg.get("schedule_hour", 9))
_PLAYLISTS    = _cfg.get("playlists") or {}
GIT_REMOTE    = f"github.com/{SITE_REPO}.git"

def _resolve_ytdlp():
    # a modern yt-dlp (brew) — the OS/pip 3.9 copy 403s on downloads
    for p in ("/opt/homebrew/bin/yt-dlp", "/usr/local/bin/yt-dlp"):
        if os.path.exists(p):
            return p
    return "yt-dlp"
YTDLP = os.environ.get("YTDLP") or _resolve_ytdlp()

def discover_playlists():
    """Every playlist on the channel, {name: playlist_id}, straight from the handle."""
    r = subprocess.run([YTDLP, "--flat-playlist", "--dump-json",
                        f"https://www.youtube.com/{CHANNEL}/playlists"],
                       capture_output=True, text=True)
    out = {}
    for ln in r.stdout.splitlines():
        try:
            j = json.loads(ln)
        except Exception:
            continue
        if j.get("id") and j.get("title") is not None:
            out[j["title"]] = j["id"]
    return out

def get_playlists():
    return dict(_PLAYLISTS) if _PLAYLISTS else discover_playlists()
