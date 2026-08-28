#!/usr/bin/env python3
"""
Ludovico DAILY go-forward — the scheduled, deterministic pipeline (NO Claude in the loop).

  1. discover  list all 14 playlists, diff against data.json  -> NEW video ids (+ merge categories for dupes)
  2. analyze   visual route (analyze_visual) for each NEW video only — never reprocess the backlog
  3. rebuild   re-derive catalogue + capsules.txt + llms-full.txt + the static site
  4. publish   commit data.json + site, push to the Pages repo

Cost/safety: only NEW videos are touched (dedup by id); MAX_NEW caps a single run; requests are paced.
Env: OPENROUTER_API_KEY, GITHUB_TOKEN, optional MAX_NEW(25) PACE(3) PUBLISH(1) GIT_REMOTE.
Usage: python3 daily.py            (discover + process + publish)
       python3 daily.py --dry-run  (just report what's new; analyze nothing)
"""
import os, sys, json, time, subprocess
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import run, analyze_visual

OUT  = run.OUT
SITE = os.path.join(OUT, "site")
MAX_NEW = int(os.environ.get("MAX_NEW", str(run.config.MAX_NEW)))
PACE    = float(os.environ.get("PACE", "3"))
GIT_REMOTE = os.environ.get("GIT_REMOTE", run.config.GIT_REMOTE)

def discover():
    """Return (data, {new_vid: sorted[categories]}, {vid: title}); merges new categories into existing videos."""
    data = run.load_data()
    dead = set(data.get("unavailable", []))            # private/deleted — recorded so we don't retry every run
    pls = run.config.get_playlists()
    data["playlists"] = [{"name": n, "id": p} for n, p in pls.items()]
    newcats, titles = {}, {}
    for name, pid in pls.items():
        listing = run.list_playlist(pid)
        for vid, title in listing:
            if vid in data["videos"]:
                cats = set(data["videos"][vid].get("categories", []))
                if name not in cats:
                    cats.add(name); data["videos"][vid]["categories"] = sorted(cats)
            elif vid not in dead:
                newcats.setdefault(vid, set()).add(name); titles[vid] = title
        print(f"  [{name}] {len(listing)} listed")
    return data, {v: sorted(c) for v, c in newcats.items()}, titles

def publish(msg):
    tok = os.environ.get("GITHUB_TOKEN", "")
    if not tok:
        print("  ! no GITHUB_TOKEN — skipping push"); return
    subprocess.run(["cp", os.path.join(OUT, "data.json"), os.path.join(SITE, "data.json")])
    subprocess.run(["git", "-C", SITE, "add", "-A"])
    r = subprocess.run(["git", "-C", SITE, "-c", "user.email=bot@local", "-c", "user.name=ludovico",
                        "commit", "-q", "-m", msg])
    if r.returncode != 0:
        print("  (nothing to commit)"); return
    # Push with the token supplied via a credential helper reading $GITHUB_TOKEN from the env —
    # never in argv or the remote URL, so a failed push can't leak it into the log. Errors are scrubbed.
    helper = 'credential.helper=!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f'
    # `credential.helper=` first RESETS the list (so a stale osxkeychain/cache entry can't shadow us),
    # then our inline helper supplies the current token from the env.
    p = subprocess.run(["git", "-C", SITE, "-c", "credential.helper=", "-c", helper,
                        "push", "-q", f"https://{GIT_REMOTE}", "main"],
                       env={**os.environ, "GITHUB_TOKEN": tok}, capture_output=True, text=True)
    if p.returncode == 0:
        print("  ✔ pushed")
    else:
        err = (p.stderr or p.stdout or "").replace(tok, "***") if tok else (p.stderr or "")
        print(f"  ✗ push failed (rc={p.returncode}) — likely an expired/invalid GITHUB_TOKEN: {err.strip()[-200:]}")

def main():
    dry = "--dry-run" in sys.argv
    print("discover…")
    data, newcats, titles = discover()
    new = list(newcats)
    print(f"\n{len(new)} new video(s) vs {len(data['videos'])} known")
    if dry:
        for v in new[:50]:
            print(f"  NEW {v}  [{', '.join(newcats[v])}]  {titles.get(v,'')[:60]}")
        return
    capped = len(new) > MAX_NEW
    if capped:
        print(f"  capping at MAX_NEW={MAX_NEW} (the rest catch up next run)")
        new = new[:MAX_NEW]
    ok = fail = 0
    for i, vid in enumerate(new, 1):
        try:
            rec, usage, nf = analyze_visual.analyze(vid, categories=newcats[vid])
            data["videos"][vid] = rec; ok += 1
            print(f"  [{i}/{len(new)}] ✓ {vid} {nf}f  {rec['title'][:48]}")
        except Exception as e:
            msg = str(e); fail += 1
            if any(k in msg for k in ("Private video", "unavailable", "removed", "Deleted",
                                      "members-only", "does not exist", "Sign in to confirm")):
                data.setdefault("unavailable", [])
                if vid not in data["unavailable"]:
                    data["unavailable"].append(vid)        # don't retry next run
                msg += " [unavailable]"
            print(f"  [{i}/{len(new)}] ✗ {vid}: {msg[:150]}")
        run.save_data(data)
        time.sleep(PACE)
    run.save_data(data)
    run.cmd_build([])
    subprocess.run([sys.executable, os.path.join(ROOT, "gen_site.py")], check=True)
    if ok > 0 and os.environ.get("PUBLISH", "1") == "1":
        publish(f"daily: +{ok} new video(s) via visual route")
    print(f"\ndone: new={len(new)} ok={ok} fail={fail}{' (capped)' if capped else ''} | total videos={len(data['videos'])}")

if __name__ == "__main__":
    main()
