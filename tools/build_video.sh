#!/bin/sh
# Assemble the demo video from captured stills plus a narration track.
# usage: sh tools/build_video.sh <stills-dir> <narration.wav|mp3|none> [out.mp4]
# Each still is held for the seconds in TIMING, in order. 1280x720, H.264.
set -e
DIR=${1:?stills dir}
NARR=${2:-none}
OUT=${3:-/downloads/failsafe-demo.mp4}
TIMING="6 18 22 16 20 18 12"   # seconds per beat, sums to 112s
LIST=$(mktemp)
i=0
set -- $TIMING
for f in "$DIR"/*.png; do
  [ $# -eq 0 ] && break
  printf "file '%s'\nduration %s\n" "$f" "$1" >> "$LIST"
  shift
  i=$((i+1))
done
last=$(ls "$DIR"/*.png | tail -1)
printf "file '%s'\n" "$last" >> "$LIST"
if [ "$NARR" = "none" ]; then
  ffmpeg -y -loglevel error -f concat -safe 0 -i "$LIST" \
    -vf "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=0x070c12,fps=30" \
    -c:v libx264 -pix_fmt yuv420p -movflags +faststart "$OUT"
else
  ffmpeg -y -loglevel error -f concat -safe 0 -i "$LIST" -i "$NARR" \
    -vf "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=0x070c12,fps=30" \
    -c:v libx264 -pix_fmt yuv420p -c:a aac -b:a 128k -shortest -movflags +faststart "$OUT"
fi
rm -f "$LIST"
ffprobe -v error -show_entries format=duration,size -of default=nw=1 "$OUT"
