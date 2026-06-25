#!/usr/bin/env bash
# Ludovico — one daily pass (discover new videos -> visual analyze -> rebuild -> publish).
# Invoked by launchd, or run by hand. All output is appended to out/daily.log.
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"   # brew yt-dlp / deno / ffmpeg / git
for envf in .env ../.env; do [ -f "$envf" ] && { set -a; source "$envf"; set +a; break; }; done
mkdir -p out
{
  echo "===== $(date '+%Y-%m-%d %H:%M:%S') ====="
  /usr/bin/python3 daily.py
  echo "----- exit $? @ $(date '+%H:%M:%S') -----"
} >> out/daily.log 2>&1
