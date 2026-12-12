#!/usr/bin/env bash
# mix.sh <video_with_voice.mp4> <narration.wav> <bgm.wav> <out.mp4> [music_offset_LU]
# Music sits OFFSET LU under the voice, ducks further while the voice speaks, then the mix is set to -14 LUFS.
set -euo pipefail
V="$1"; N="$2"; M="$3"; O="$4"; OFF="${5:--11}"
lufs(){ ffmpeg -hide_banner -i "$1" -af ebur128 -f null - 2>&1 | grep -E "^\s+I:" | tail -1 | awk '{print $2}'; }
LV=$(lufs "$N"); LM=$(lufs "$M")
G=$(python3 -c "print(round(($LV)+($OFF)-($LM),2))")
ffmpeg -y -loglevel error -i "$V" -i "$N" -i "$M" -filter_complex \
"[1:a]aresample=48000,aformat=channel_layouts=stereo,asplit=2[v][sc];\
[2:a]aresample=48000,aformat=channel_layouts=stereo,volume=${G}dB[m];\
[m][sc]sidechaincompress=threshold=0.03:ratio=4:attack=25:release=400[md];\
[v][md]amix=inputs=2:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]" \
-map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -movflags +faststart "$O"
echo "voice $LV LUFS, music $LM LUFS -> music gain ${G} dB; final $(lufs "$O") LUFS"
