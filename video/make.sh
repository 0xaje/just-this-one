#!/bin/sh
# Draws the video in four parts at the same time, then joins them with the narration.
cd "$(dirname "$0")" || exit 1
for n in 0 1 2 3; do node render.js part $n 4 & done; wait
for n in 0 1 2 3; do echo "file 'part$n.mp4'"; done > build/parts.txt
ffmpeg -v error -y -f concat -i build/parts.txt -i build/voice.wav -af "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000" \
  -c:v copy -c:a aac -b:a 192k -shortest -movflags +faststart build/just-this-one.mp4
ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,nb_frames -of default=nw=1 build/just-this-one.mp4
