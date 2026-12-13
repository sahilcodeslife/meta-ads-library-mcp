# Gotchas already solved (grep here before debugging)

## Collection
- **`ad_library_records` stops at ~30 cards** with default scrolling on a page showing ~180 results.
  Fix: `scroll_rounds=80, wait_seconds=12, max_ads=300`. Compare `len(ads)` with `results_on_page` in records.json.
  If still short, split by date window: pass the Ad Library URL with `start_date[min]` / `start_date[max]` params
  and merge by library_id (only the oldest windows matter for "longest running").
- **Signed media URLs expire** (hours). Download right after collecting.
- `jq` isn't installed: use `python3 -I -c`.
- WebFetch on a JS-rendered landing page returns only the title. Use `capture_funnel.py` (Playwright, repo venv).

## Funnel walking
- Quiz options are styled divs, not buttons; multi-select steps keep CONTINUE disabled until an option is picked.
  Rating scales are bare digits (no letters). Loading screens ("Reading your stress signals") advance by themselves.
  All handled in `capture_funnel.py`; if it stalls, open the last `quiz-NN.png`.
- `wait_until="networkidle"` times out on funnel pages (tracking keeps the network busy). The script waits for
  `domcontentloaded` + 6 s.
- The same ad link redirected to `/v96562` on one visit and `/v96558` on another: funnels are A/B tested. Record
  the URL actually walked.
- At an email gate, stop and ask the user. Don't invent an address for a real signup form.

## Transcription (Jetson)
- whisper.cpp is CUDA-built but allocation fails:
  `NvMapMemAllocInternalTagged: 1075072515 error 12` then `GGML_ASSERT(buffer) failed`. Run with `-ng` (CPU);
  `transcribe_batch.sh` does. CPU large-v3-turbo-q5_0 ≈ 2.2× the audio length (3.9 h for 106 min).
- The user's `~/.local/bin/transcribe` lacked `-ng` (and hides stderr) as of 2026-11-27, so it fails silently.
- Decoded WAVs go to `/ssd/scratch/transcribe`, not `/tmp` (microSD).
- Extract audio with ffmpeg `-vn`; GStreamer decodebin picks the broken GPU decoder on video.
- `tmux kill-session` does not kill the `xargs … | tee` children. `pkill -f transcribe_batch` (it may report exit
  144 because it matches its own shell), then confirm with `pgrep -f whisper-cli` returning nothing.
- whisper loops the last line over a music tail ("I'm going to be waiting for you on the other side" ×12). It's
  not script; note it, don't count it.

## Analysis
- Brand names come out mangled ("Brook Burke", "Brooke, Brooke", "Broke-Burke"), and "HIIT" as "Hit". Fix with
  `sed -i -E` on both `.txt` and `.srt`, count variants with `grep -ohiE … | sort | uniq -c` before and after, and
  confirm the fix against burned-in captions in the frames (the captions are the script).
- **Correcting transcripts can break signature phrases** ("hit and jumping" → "hiit and jumping" dropped two modules
  silently). After any correction, re-run `tag_modules.py` and check that every expected module still appears.
- `segment_modules.py` (5-gram overlap) merges a hook family shared by 10 ads into the "shared" run, and lines under
  5 words fall below the n-gram size. Use it for a first look only; read with `novel_lines.py`.
- A body that quotes another body's opening line gets tagged as both → `"absorbs"` in the signature.
- Identical audio under different visuals = a visual test; the same words with a different audio md5 = a re-voice
  or re-cut (e.g. the same UGC script re-cast with a different woman). Check both before calling ads "different".
- `ai_media_label` in records.json was False while every frame carried a burned-in "This ad includes AI-generated or
  AI-enhanced content". Trust the frames.

## Site
- Binding the server to `0.0.0.0` was blocked by the auto-mode permission check. Serve on `127.0.0.1` and give the
  user `ssh -L 8765:localhost:8765 <user>@<jetson-ip>`, or the `--host 0.0.0.0` command to run themselves.
- `python -m http.server` doesn't answer Range requests, so the video can't seek. Use `serve.py`.
- The server's tmux session was gone a day later and the user found a dead page. Before saying the site is up, run
  `site.sh status`. To relaunch, run `analysis/<slug>/site.sh`; it also clears a stale server off the port first.
- `rm -rf` in a test command got the whole command denied. Use a fresh directory instead of deleting one.
