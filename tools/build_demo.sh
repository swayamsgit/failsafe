#!/bin/sh
# Assemble the demo video from captured stills, with or without narration.
# usage: sh tools/build_demo.sh <out.mp4> [narration-dir]
#   narration-dir holds one audio file per beat, named so they sort in beat order
#   (a1.wav, a2.wav ... ). Without it the beats use the fallback durations.
set -e
OUT=${1:-/downloads/failsafe-demo.mp4}
NARR=${2:-none}
WORK=/tmp/demo-build
rm -rf "$WORK"; mkdir -p "$WORK"

STILLS="/downloads/capture/00-story.png
/downloads/term/demo-1.png
/downloads/term/demo-2.png
/downloads/term/demo-4.png
/downloads/capture/02-held.png
/downloads/term/bench-1.png
/downloads/capture/07-ops.png"
FALLBACK="15 18 24 20 14 15 12"

i=0
set -- $FALLBACK
: > "$WORK/segments.txt"
for img in $STILLS; do
  i=$((i+1))
  D=$1; shift
  if [ "$NARR" != "none" ]; then
    clip=$(ls "$NARR" | sed -n "${i}p")
    if [ -n "$clip" ]; then
      ffmpeg -y -loglevel error -i "$NARR/$clip" -ar 48000 -ac 1 -c:a pcm_s16le "$WORK/a$i.wav"
      A=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$WORK/a$i.wav")
      D=$(python3 -c "print(round(float('$A')+1.0,3))")
    fi
  fi
  echo "beat $i  $D s  $(basename "$img")"
  # no zoom: a transcript frame that loses its first character is worse than a still
  ffmpeg -y -loglevel error -loop 1 -framerate 30 -i "$img" -t "$D" \
    -vf "scale=1280:720:flags=lanczos,format=yuv420p,fade=t=in:st=0:d=0.4,fade=t=out:st=$(python3 -c "print(round($D-0.4,3))"):d=0.4" \
    -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p "$WORK/s$i.mp4"
  printf "file '%s'\n" "$WORK/s$i.mp4" >> "$WORK/segments.txt"
done

ffmpeg -y -loglevel error -f concat -safe 0 -i "$WORK/segments.txt" -c copy "$WORK/video.mp4"

if [ "$NARR" = "none" ]; then
  cp "$WORK/video.mp4" "$OUT"
else
  # a half second of room before and after each line, so the beats breathe
  ffmpeg -y -loglevel error -f lavfi -t 0.5 -i anullsrc=r=48000:cl=mono -c:a pcm_s16le "$WORK/sil.wav"
  : > "$WORK/audio.txt"
  printf "file '%s'\n" "$WORK/sil.wav" >> "$WORK/audio.txt"
  j=1
  while [ $j -le $i ]; do
    printf "file '%s'\n" "$WORK/a$j.wav" >> "$WORK/audio.txt"
    printf "file '%s'\n" "$WORK/sil.wav" >> "$WORK/audio.txt"
    j=$((j+1))
  done
  ffmpeg -y -loglevel error -f concat -safe 0 -i "$WORK/audio.txt" -c:a pcm_s16le "$WORK/narration.wav"
  ffmpeg -y -loglevel error -i "$WORK/video.mp4" -i "$WORK/narration.wav" \
    -c:v copy -af "volume=-2.5dB" -c:a aac -b:a 128k -shortest -movflags +faststart "$OUT"
fi

ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate \
  -of default=nw=1 "$OUT"
