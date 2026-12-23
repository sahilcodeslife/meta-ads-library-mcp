---
name: ad-teardown
description: Full competitor ad teardown from the Meta Ad Library, ending in a local click-through research website. Pulls an advertiser's longest-running ads, downloads them, transcribes every video locally with whisper, splits the scripts into swappable hooks / shared bodies / closes, breaks each winning format down with the ecom-sauce RMBC knowledge base (UMP, UMS, hook grades, awareness, proof, offer, beat maps), captures the landing page and walks the quiz funnel, writes port notes for the user's own offer, then builds and serves a site to click through all of it (video synced to transcript, timelines, hook library, funnel screens). Use it whenever the user pastes a facebook.com/ads/library link or names an advertiser and asks to pull, analyse, transcribe or break down their ads, find their winning formats, hooks, UMP/UMS or angles, do an RMBC breakdown, see what a competitor is running or scaling, or wants a website or dashboard to look through ad research. Use it even if they don't say "teardown".
---

# Ad teardown: Ad Library page → RMBC breakdown → research website

The first run of this workflow is the worked example:
`/ssd/projects/ecom/meta-ads-library-mcp/analysis/black-woman-fatloss/`. It covers Brooke Burke Body's 50
longest-running ads. Open its `REPORT.md` and one `breakdowns/*.md` before writing; it's the depth to match.

`$SKILL` below means this skill's base directory, and `$REPO` means `/ssd/projects/ecom/meta-ads-library-mcp`
(on another machine, such as the Mac: wherever this repo is cloned).
The repo holds the facebook-ads MCP and a Python venv with Playwright (`$REPO/venv/bin/python`). Run plain
scripts with `python3 -I`. The facebook-ads MCP is configured for `$REPO` and `/ssd/projects/ecom/cartoon-ads`.
In any other project the `mcp__facebook-ads__*` tools won't exist, so tell the user to run it from one of those.

## What the user gets

- `analysis/<slug>/REPORT.md`: winning formats ranked, a one-screen card per format, the account-level UMP/UMS,
  cross-format patterns, the funnel, a templated #1 format, port notes for their offer, method and sources.
- `breakdowns/`: one file per format with a beat map, the RMBC questions, UMP/UMS, proof, hooks and port notes.
  Also `hooks.md` (every hook ranked and graded) and `modules.md` (every script block word for word).
- Transcripts, frames, funnel captures, and the `module_table.csv` data behind every claim.
- A local website at `http://127.0.0.1:8765/site/` showing all of it.

## 0. Pin down the job (one round of questions, then go)

From the user's message, get:
- the Ad Library URL (or the advertiser name; find the page with `search_ad_library`);
- how many ads (default: the 50 longest-running);
- active only (default: whatever the URL says);
- a folder slug;
- **the offer the port notes are for.** It decides what the analysis is *for*, so ask if it isn't obvious.

Ask only what's missing, in one AskUserQuestion. Useful defaults: large-v3-turbo on every unique audio track, and
"breakdown + port notes" (no full scripts). "N ads" means N distinct ad cards by days running; collated
duplicates are counted but not ranked.

## 1. Collect everything on the page, then rank

```
mcp__facebook-ads__ad_library_records(url=<the Ad Library URL>, max_ads=300, scroll_rounds=80, wait_seconds=12,
                                      save_to="analysis/<slug>/records.json")
python3 -I $SKILL/scripts/top_by_days.py analysis/<slug>/records.json analysis/<slug> 50
```
Check that the number of cards matches the page's `results_on_page`. Short? See `references/gotchas.md`
(date windows). The ranking ties on days running and breaks ties by the page's impression order. `top50.csv`
carries each ad's impression rank (its position when the Library sorts by impressions): keep it, because it's the
"still getting spend" signal.

## 2. Download now: signed media URLs expire within hours

```
mcp__facebook-ads__download_ad_media(library_ids=[the top-N ids], out_dir="analysis/<slug>/media", name_prefix="ad",
                                     records_file="analysis/<slug>/records.json", dedupe=True)
python3 -I $SKILL/scripts/queue_media.py analysis/<slug>
```
`queue_media.py` fingerprints the audio and writes `transcribe_queue.txt`, one entry per **unique** audio track,
longest-running first. It prints the identical-audio pairs (same voice, different visuals = a visual test) and the
CPU hours needed. Add `analysis/*/media/` to `.gitignore`.

## 3. Transcribe in tmux (hours: start it before anything else)

```
cd analysis/<slug> && tmux new-session -d -s <slug>-tx \
  "tr '\n' '\0' < transcribe_queue.txt | xargs -0 $SKILL/scripts/transcribe_batch.sh transcripts 2>&1 | tee transcribe.log"
```
It runs on CPU (`-ng`; the Jetson's CUDA build can't allocate), takes about 2.2× the audio length, skips finished
files, and resumes if relaunched. Wait with a background until-loop on `ALL DONE|FAILED` in `transcribe.log`.
Don't poll. Do steps 4–5 meanwhile, and keep heavy CPU work light while whisper runs.

## 4. While whisper runs: look at the ads and the funnel

```
python3 -I $SKILL/scripts/frames.py analysis/<slug>          # frames at 0.5/2.5/5 s + frames/sheet-N.jpg
$REPO/venv/bin/python -I $SKILL/scripts/capture_funnel.py <landing url> analysis/<slug>/funnel/walk --walk
```
- **Contact sheets:** read every `frames/sheet-N.jpg` with Read. Note each hook family's visual: who is on screen, the
  burned-in caption, and the visual pre-hook (the first 1–3 s, often tested separately from the voice).
- **Funnel:** the walker clicks through the quiz and saves every screen (`quiz.txt` + `quiz-NN.png`). It stops at an
  email gate or a paywall. At an email gate, stop and ask the user. Don't type an invented address into a real
  signup form. If it stalls, look at the last screenshot. Note which funnel version the link redirected to
  (A/B tests). After REPORT's funnel table is written (step 6, which supplies the screen-type labels), run
  `$REPO/venv/bin/python -I $SKILL/scripts/funnel_pdf.py analysis/<slug>`. It writes
  `funnel/<brand>-quiz-screens.pdf`, a single file of every screen to share as design reference.
- **Knowledge base:** read the RMBC lens docs listed in `references/rmbc-lens.md`.

## 5. When transcripts land: find the script blocks

Most scaled advertisers build ads from swappable parts. Find them before writing anything:

1. **Fix systematic mishearings:** brand names, product names, jargon. Use `sed -i -E` on `.txt` and `.srt`.
   Count variants before and after with `grep -ohiE … | sort | uniq -c`. Spot-check 3+ transcripts against the
   burned-in captions in the frames.
2. `python3 -I $SKILL/scripts/novel_lines.py transcripts transcribe_queue.txt` prints every transcript,
   longest-running first. Text already seen is collapsed, and `[n]` shows how many other ads share each line. Jumps
   in `n` are block boundaries. Read all of it.
3. Write `module_signatures.json` with hooks `H*`, bodies `B*` and closes `C*`. Format and phrase rules are in
   `references/writeups.md`.
4. `python3 -I $SKILL/scripts/tag_modules.py module_signatures.json transcripts transcripts/module_map.json`.
   Read the printed sequences. Every ad should be a clean chain with no long unmatched stretches. Fix the phrases
   until it is (watch for one block quoting another's opening line: use `absorbs`).
5. Write `formats.json`: one rule per shared body, most specific first. Then run
   `python3 -I $SKILL/scripts/module_table.py top50.csv transcripts/module_map.json media_hashes.txt formats.json module_table.csv`.
   It must end `unmapped: none`. It prints cards, ads, videos, oldest age and impression rank per format, which is
   the ranking evidence.

After any later transcript correction, re-run 4–5: a corrected word can silently break a signature phrase.

## 6. Analyse and write

Rank formats by reach (cards and ads), age, and current delivery (impression rank). For each format, apply the
RMBC lens (`references/rmbc-lens.md`):
- the five questions;
- a beat map with timestamps and word counts, labelled with the 9-step video body;
- big idea, UMP in three steps and UMS macro → micro, each backed by verbatim lines;
- whether the mechanism actually holds up;
- awareness and sophistication;
- the proof stack;
- the hooks graded on the 5 criteria and typed;
- the offer and destination;
- port notes for the user's offer.

```
python3 -I $SKILL/scripts/write_modules_md.py analysis/<slug>     # breakdowns/modules.md, generated
python3 -I $SKILL/scripts/refresh_tables.py analysis/<slug>       # fills <!-- ADS_TABLE --> in each format file
```
Then write `breakdowns/<L>-<slug>.md` per format, `breakdowns/hooks.md` and `REPORT.md`, using the exact headings
and table shapes in `references/writeups.md`; the site parses them. **Compute every number you quote** with a
script over `module_table.csv`. Hand counts went wrong several times in the first teardown.

## 7. Verify

- `top50.csv` has N rows, sorted by days running.
- Every card maps to a non-empty `.txt` and `.srt` (`module_table.py` → `unmapped: none`).
- ffprobe durations match the records.
- 3+ transcripts spot-checked against frames.
- Every relative link in REPORT and the breakdowns resolves.
- Every ad id cited is in the set (or flagged as outside it).
- Every UMP/UMS claim carries a verbatim line.

## 8. Build and serve the site

Write `analysis/<slug>/site_config.json` (fields in `references/writeups.md`). Then:
```
python3 -I $SKILL/scripts/build_site.py analysis/<slug>      # site/ + the analysis/<slug>/site.sh launcher
analysis/<slug>/site.sh                                       # = $SKILL/scripts/site.sh start analysis/<slug>
$REPO/venv/bin/python -I $SKILL/scripts/check_site.py http://127.0.0.1:8765/site/ <scratchpad>/shots
```
**Always launch, relaunch and stop the site with `site.sh`, never with a hand-written tmux/serve.py line.** It:
- stops whatever site server holds the port, however it was started;
- rebuilds `site/`;
- serves in tmux session `site-<port>`;
- waits until the page answers;
- prints the URL and the SSH-tunnel line.

`site.sh stop` turns the server off and `site.sh status` shows what's running. To serve on another port, add
`--port 8766`. It won't kill anything on the port that isn't a site server, so if the port is taken by
something else, pick another. If the user says "reload", "relaunch" or "restart the site", run
`analysis/<slug>/site.sh`. It's also how they launch the site themselves later.

`check_site.py` must print `OK`. Then look at 3–4 screenshots (overview, an ad page, the hook library, a format
page): it checks behaviour, not layout.

Serve on `127.0.0.1` only (the default). Binding `0.0.0.0` was blocked by the permission check, and the Jetson
has no display, so give the user both ways in:
- an SSH tunnel: `ssh -L 8765:localhost:8765 <user>@<jetson LAN ip>`, then `http://localhost:8765/site/`
  (`site.sh` prints this line with the right user and IP);
- or a command for them to run themselves to serve on their LAN: `analysis/<slug>/site.sh start --host 0.0.0.0`.

## 9. Final message

Keep it short and lead with the answer:
- how the ads are built;
- the big idea, UMP, UMS and offer in 4 lines;
- formats ranked (a small table);
- the most useful port finding;
- how to open the site;
- caveats: no spend/conversion data, impression rank is relative, any funnel step not captured, whisper issues;
- where the files are; nothing committed.

After edits, run `analysis/<slug>/site.sh` (rebuild + relaunch); a hard refresh in the browser picks it up.
Give the user these commands in the final message: `./site.sh` to start, `./site.sh stop` to stop, both
run from `analysis/<slug>/`.

## Scripts (all in `$SKILL/scripts/`; each has a usage docstring)

| Script | Does |
|---|---|
| `top_by_days.py` | rank records by days running → topN.csv/.md (impression rank, asset reuse) |
| `queue_media.py` | file + audio md5 → media_hashes.txt, transcribe_queue.txt (unique audio, ranked) |
| `transcribe_batch.sh` | local whisper.cpp large-v3-turbo, CPU, resumable; .txt + .srt |
| `frames.py` + `contact_sheet.py` | 3 frames per video + contact sheets |
| `capture_funnel.py` | landing page + quiz walk (Playwright, repo venv) |
| `funnel_pdf.py` | the walked quiz as one shareable PDF: flow table, thumbnail grid, a page per screen with its text (repo venv) |
| `novel_lines.py` | read all transcripts with repeated text collapsed and share counts |
| `segment_modules.py` | rough first look at unique vs shared runs (n-gram overlap) |
| `tag_modules.py` | signature phrases → per-ad module sequences with times and word counts |
| `module_table.py` | ads → transcript (own / same video / identical audio) → format; per-format signals |
| `write_modules_md.py` | breakdowns/modules.md from the data |
| `refresh_tables.py` | per-format ad tables in the breakdown files |
| `build_site.py` + `site_template/` | the click-through site (data.js + static app, no dependencies) |
| `site.sh` | start / stop / status the site (stops the old server, rebuilds, serves in tmux, prints URLs) |
| `serve.py` | static server with HTTP Range (video seeking); started by `site.sh` |
| `check_site.py` | renders every page, JS errors, video seek, clicks; screenshots |

Problems already solved, with the exact error text: `references/gotchas.md`.
