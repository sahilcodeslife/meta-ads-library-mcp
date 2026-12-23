#!/usr/bin/env bash
# transcribe_batch.sh OUT_DIR FILE [FILE...]
#
# Local whisper.cpp transcription of ad videos, in the order given (put the strongest ads first).
# Writes OUT_DIR/<name>.txt and OUT_DIR/<name>.srt (timestamps, for hook/beat timing).
# Skips any file whose .srt already exists, so it resumes after an interruption.
#
# Audio is extracted with ffmpeg (-vn): GStreamer's decodebin autoplugs the broken GPU decoder on video.
# CPU only on the Jetson: expect ~2.6x slower than realtime with large-v3-turbo (measured 2026-11-27).
# whisper.cpp is now built with CUDA and finds the Orin, but its buffer allocation fails
# ("NvMapMemAllocInternalTagged ... error 12", then GGML_ASSERT(buffer) failed), so -ng is the default.
# WHISPER_GPU=1 drops -ng, to retry the GPU if the box gets fixed. On macOS the GPU (Metal) is the default.
#
# On a Mac: brew install whisper-cpp ffmpeg, then set WHISPER_MODEL to a downloaded ggml model file.
[[ "$(uname)" == "Darwin" ]] && gpu_default=1 || gpu_default=0
GPU_FLAG="-ng"; [[ "${WHISPER_GPU:-$gpu_default}" == "1" ]] && GPU_FLAG=""

set -uo pipefail

WHISPER_DIR="${WHISPER_DIR:-/ssd/tools/whisper.cpp}"
MODEL="${WHISPER_MODEL:-$WHISPER_DIR/models/ggml-large-v3-turbo-q5_0.bin}"
BIN="$WHISPER_DIR/build/bin/whisper-cli"
[[ -x "$BIN" ]] || BIN="$(command -v whisper-cli || echo "$BIN")"
if [[ -d /ssd/scratch ]]; then WORK=/ssd/scratch/transcribe; else WORK="${TMPDIR:-/tmp}/transcribe"; fi
WORK="${TRANSCRIBE_TMP:-$WORK}"
THREADS="$(nproc 2>/dev/null || sysctl -n hw.ncpu)"

[[ $# -ge 2 ]] || { echo "usage: transcribe_batch.sh OUT_DIR FILE [FILE...]" >&2; exit 1; }
OUT="$1"; shift
mkdir -p "$OUT" "$WORK"
for dep in "$BIN" "$MODEL"; do [[ -e "$dep" ]] || { echo "missing $dep" >&2; exit 1; }; done

total=$#; n=0; failed=0
for IN in "$@"; do
  n=$((n + 1))
  name="$(basename "${IN%.*}")"
  if [[ -s "$OUT/$name.srt" ]]; then echo "[$n/$total] skip $name (done)"; continue; fi
  wav="$WORK/$name.$$.wav"
  t0=$(date +%s)
  if ffmpeg -nostdin -loglevel error -y -i "$IN" -vn -ac 1 -ar 16000 -c:a pcm_s16le "$wav" \
     && "$BIN" -m "$MODEL" -f "$wav" -l en -t "$THREADS" $GPU_FLAG -otxt -osrt -of "$OUT/$name" --no-prints 2>>"$OUT/whisper.err"; then
    echo "[$n/$total] done $name in $(( $(date +%s) - t0 ))s"
  else
    echo "[$n/$total] FAILED $name"; failed=$((failed + 1))
  fi
  rm -f "$wav"
done
echo "ALL DONE: $total files, $failed failed"
