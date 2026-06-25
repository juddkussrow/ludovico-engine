#!/usr/bin/env bash
# Ludovico installer — deps + site repo + daily launchd schedule. Idempotent; safe to re-run.
set -euo pipefail
cd "$(dirname "$0")"
ENGINE="$(pwd)"
echo "▶ Ludovico installer  ($ENGINE)"

[ -f config.json ] || { echo "✗ config.json missing"; exit 1; }
if [ ! -f .env ] && [ ! -f ../.env ]; then
  echo "✗ no .env — run:  cp .env.example .env  then add OPENROUTER_API_KEY + GITHUB_TOKEN"; exit 1
fi
CHANNEL=$(python3 -c "import config;print(config.CHANNEL)")
SITE_REPO=$(python3 -c "import config;print(config.SITE_REPO)")
HOUR=$(python3 -c "import config;print(config.SCHEDULE_HOUR)")
echo "  profile: $CHANNEL  →  github.com/$SITE_REPO  (daily @ ${HOUR}:00)"

# --- deps via Homebrew (a modern yt-dlp + deno are required to get past YouTube's JS challenge) ---
command -v brew >/dev/null || { echo "✗ Homebrew required — https://brew.sh"; exit 1; }
for pkg in yt-dlp ffmpeg deno; do
  brew list "$pkg" >/dev/null 2>&1 || { echo "  installing $pkg…"; brew install "$pkg"; }
done
echo "  ✓ yt-dlp $(/opt/homebrew/bin/yt-dlp --version 2>/dev/null) · deno · ffmpeg"

# --- site repo clone (the published site + data.json = the durable state) ---
for envf in .env ../.env; do [ -f "$envf" ] && { set -a; source "$envf"; set +a; break; }; done
mkdir -p out out/avt
if [ ! -d out/site/.git ]; then
  echo "  cloning github.com/$SITE_REPO → out/site"
  git clone "https://x-access-token:${GITHUB_TOKEN}@github.com/${SITE_REPO}.git" out/site 2>/dev/null \
    || { echo "  (new/empty repo — initializing)"; mkdir -p out/site; ( cd out/site && git init -q && git branch -M main ); }
fi
# resume from the published state on a fresh machine (never reprocess)
[ -f out/data.json ] || { [ -f out/site/data.json ] && cp out/site/data.json out/data.json && echo "  seeded out/data.json from published site"; }

# --- daily schedule via launchd ---
PLIST="$HOME/Library/LaunchAgents/com.ludovico.daily.plist"
mkdir -p "$HOME/Library/LaunchAgents"
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.ludovico.daily</string>
  <key>ProgramArguments</key><array><string>${ENGINE}/run_daily.sh</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>${HOUR}</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardOutPath</key><string>${ENGINE}/out/launchd.log</string>
  <key>StandardErrorPath</key><string>${ENGINE}/out/launchd.log</string>
  <key>RunAtLoad</key><false/>
</dict></plist>
PL
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load -w "$PLIST"
echo "  ✓ scheduled com.ludovico.daily (daily @ ${HOUR}:00; runs at next wake if asleep then)"
echo
echo "✔ Installed."
echo "    run now:    ./run_daily.sh        watch: tail -f out/daily.log"
echo "    unschedule: launchctl unload \"$PLIST\""
