# Ludovico — a daily, self-updating digest of any YouTube channel

Ludovico watches a YouTube channel's playlists and turns every **new** video into:

- a clean, searchable **website** (Brief tab = video cards by week · Catalogue tab = every product/tool mentioned, deduped + linked),
- a per-video **AI context capsule** + full `.avt` transcript, so an LLM can answer questions about a video *without re-watching it* (`llms.txt` / `llms-full.txt`),

and **publishes it to GitHub Pages once a day, on its own.** The "profile" — which channel to digest — is just a config value, so you can point it at any channel (or run several).

> Example: <https://juddkussrow.github.io/ludovico/> (the `@octopusinc_` AI-tools channel — ~1,850 videos).

## How it works

`daily.py` (no LLM-agent loop — pure script, so it's cheap and predictable):

1. **discover** — auto-lists the channel's playlists from the handle, diffs against `data.json` → only *new* video ids (a video in several playlists is processed once, tagged many).
2. **analyze (visual route)** — downloads each new video at 480p → samples ~20 keyframes (ffmpeg) → **Gemini Flash** reads the frames *and* the captions → summary, product links, and a labeled capsule; writes a full `videos/<id>.avt`.
3. **rebuild** — regenerates the static site + `llms.txt` family from `data.json`.
4. **publish** — commits and pushes to your site repo (GitHub Pages serves it).

**Cost:** ≈ **$0.007 per video** (Gemini only). yt-dlp, ffmpeg, the site, and GitHub Pages are free. There is no per-run Claude/Anthropic cost.

## Set it up for your own channel (~5 minutes, macOS)

**Prereqs:** macOS + [Homebrew](https://brew.sh). The installer adds `yt-dlp`, `deno`, `ffmpeg` (a current yt-dlp + deno are needed to get past YouTube's JS challenge).

1. **Clone**
   ```bash
   git clone https://github.com/juddkussrow/ludovico-engine && cd ludovico-engine
   ```
2. **Create a site repo** — an empty GitHub repo (e.g. `you/my-digest`), then enable **Settings → Pages → Deploy from a branch → `main` / root**.
3. **Add keys**
   ```bash
   cp .env.example .env       # then edit:
   #   OPENROUTER_API_KEY  -> https://openrouter.ai/keys
   #   GITHUB_TOKEN        -> a PAT with 'repo' scope
   ```
4. **Pick the profile** — edit `config.json`:
   ```json
   { "channel": "@some_channel", "site_repo": "you/my-digest", "site_title": "My Digest" }
   ```
5. **Install** (deps + clone site repo + schedule the daily run)
   ```bash
   ./install.sh
   ```
6. **First run** (back-fills recent videos; `max_new_per_run` caps each pass, so re-run to catch up a large backlog)
   ```bash
   ./run_daily.sh          # watch: tail -f out/daily.log
   ```

Your site goes live at `https://you.github.io/my-digest/`, and updates itself daily from then on.

## `config.json`

| key | meaning |
|---|---|
| `channel` | the YouTube handle to digest, e.g. `@octopusinc_` *(the only required input)* |
| `site_repo` | `owner/name` of the GitHub repo it publishes to (Pages) |
| `site_title` | display name in the site header |
| `vision_model` | OpenRouter model id (default `google/gemini-2.5-flash`) |
| `max_frames` | frames sampled per video — cost/quality lever (default `20`) |
| `max_new_per_run` | max new videos per run (default `25`) |
| `schedule_hour` | hour 0–23 to run daily (default `9`) |
| `playlists` | `{}` = auto-discover from the handle; or pin `{ "Name": "PL..." }` |

## Moving to a new laptop / re-hooking up

Clone the engine again, add your `.env` + `config.json`, run `./install.sh`. It re-clones your site repo and **resumes from the published `data.json`** — it never reprocesses videos you already have. All durable state lives in the site repo, not on the laptop.

## Good to know

- It runs **when the Mac is awake**. If the machine is asleep at the scheduled hour, launchd runs it at the next wake — so opening your laptop daily is enough.
- **Why local and not the cloud?** Cloud/serverless runners (GitHub Actions, etc.) use datacenter IPs that hit YouTube's "confirm you're not a bot" check and need your YouTube cookies uploaded (and re-uploaded as they expire). A local run on your own IP avoids all of that.
- Manage the schedule:
  ```bash
  launchctl unload ~/Library/LaunchAgents/com.ludovico.daily.plist   # stop
  launchctl load -w ~/Library/LaunchAgents/com.ludovico.daily.plist  # start
  ```
- Files: `daily.py` (orchestrator) · `analyze_visual.py` (download→frames→Gemini) · `gen_site.py` (site) · `run.py` (shared helpers) · `config.py` (config loader).
