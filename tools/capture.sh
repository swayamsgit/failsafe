#!/bin/sh
# Capture the stills the demo video is built from, from the running console.
# usage: sh tools/capture.sh [outdir] [port]
set -e
OUT=${1:-/downloads/capture}
PORT=${2:-8099}
cd "$(dirname "$0")/.."
mkdir -p "$OUT"
rm -f "$OUT"/*.png
PORT=$PORT nohup python3 -m failsafe web > /tmp/capture-app.log 2>&1 &
APP=$!
trap 'kill $APP 2>/dev/null' EXIT
sleep 10
shot() {  # shot <name> <seconds-to-wait-before>
  sleep "$2"
  google-chrome --headless=new --disable-gpu --no-sandbox --hide-scrollbars \
    --force-device-scale-factor=1 --window-size=1600,900 --virtual-time-budget=4000 \
    --screenshot="$OUT/$1.png" "http://127.0.0.1:$PORT${3:-/}" >/dev/null 2>&1 || echo "shot $1 failed"
  echo "  $1"
}
# beat 0: the story page, for the title card
shot 00-story 2 /
# beat 1: the console, quiet
shot 01-idle 2 /console
# beat 2: the composition attack lands and the call is held
shot 02-held 14 /console
# beat 3: the approval card with the evidence on it
shot 03-evidence 2 /console
# beat 4: approve it, the call goes through
shot 04-approved 6 /console
# beat 5: the denials that follow
shot 05-denials 12 /console
# beat 6: the ledger, verified
shot 06-ledger 8 /console
# beat 7: the graph check, in a terminal-looking still
shot 07-ops 1 /v1
echo "stills in $OUT"
