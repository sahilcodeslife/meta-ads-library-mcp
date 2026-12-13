# Write-up formats (the site builder parses these, so keep the shapes)

`build_site.py` reads the analysis folder, not free text, so a few headings and table shapes are fixed. Everything
else in the prose is yours to write. The Brooke Burke Body teardown is a complete worked example:
`/ssd/projects/ecom/meta-ads-library-mcp/analysis/black-woman-fatloss/` (open its REPORT.md and one breakdown
before writing; match their depth, not their wording).

## Folder

```
analysis/<slug>/
  records.json  top50.csv  top50.md          collection + ranking
  media/  media_hashes.txt  transcribe_queue.txt  transcribe.log   (media/ is gitignored)
  frames/  (3 frames per video + order.txt + sheet-N.jpg)
  funnel/  landing.png/.txt + <walk-dir>/ (quiz.txt, quiz-NN.png, landing.*)
  transcripts/  ad-<id>.txt/.srt, module_map.json, whisper.err
  module_signatures.json  formats.json  module_table.csv
  breakdowns/  <L>-<slug>.md per format, hooks.md, modules.md
  REPORT.md  site_config.json  site/
```

## module_signatures.json

```json
{
 "H1": {"name": "Sarah, 56 before/after board", "phrases": ["if your belly looks like this", "want you to meet sarah"]},
 "B4": {"name": "…", "phrases": ["i've spent years in this space", "…"], "absorbs": ["B2"], "rep": "1699205024632321",
        "note": "shown under the module header"},
 "H17": {"name": "Supercut of hook lines", "phrases": ["…"], "text_range": [0, 47]}
}
```
- Ids: `H<n>` hooks (swapped openers), `B<n>` bodies (shared persuasion block), `C<n>` closes (shared CTA block).
  The site colours by the letter. Number hooks in order of discovery; ranks come from the data.
- Phrases: lowercase, 4–8 words, unique to that block, ideally from its *first* line (the block starts at the first
  segment containing any phrase). Avoid proper nouns and words whisper mishears; write them in the *corrected*
  spelling, because transcripts get corrected before tagging (see gotchas).
- `absorbs`: this block quotes another block's opening line; drop that block's later hit.
- `rep` / `text_range` / `note`: only for `write_modules_md.py` (which ad's text to print, a range the tagger can't
  bound, a note).

## formats.json

Ordered list, first match wins, so put the most specific rule first:
```json
[{"id": "E", "name": "…", "requires": ["B4"]}, {"id": "A", "name": "…", "requires": ["B1"]}, {"id": "F", "name": "…", "requires": []}]
```
A format = a shared body (+ close). The last rule with `"requires": []` catches standalone ads. Letters A, B, C …
are assigned by your ranking (A = the control); the file order is just matching priority.

## breakdowns/<L>-<slug>.md (one per format)

```
# Format A: <hook> → <body> → <close>
<signal paragraph: cards, ads, videos, oldest, impression ranks; one-line verdict>
<code block with the shape and per-module timings/words>
## The ads
<!-- ADS_TABLE -->            ← refresh_tables.py fills this from module_table.csv
## Beat map: <ad id> (<why this ad>, <length>, <words>)
| Time | Beat | Words | Verbatim (whisper) | On screen |      ← beats named with the RMBC2 9 steps
## RMBC2's five questions      (table: Question | Answer)
## Big idea, UMP and UMS       (04-3 three steps, macro/micro UMS, how the mechanism holds up)
## Proof stack
## Hooks used on this body     (table: Hook | Cards here | Best impr rank | Opening line)
## Port notes: <the user's offer>
**What transfers** … **What to swap** … **Risks** …
```
Short formats can drop sections that don't apply (say "There is no UMP" rather than inventing one).

## breakdowns/hooks.md

The ranked table is parsed row by row. Keep exactly these 9 columns and no `|` inside cells:
```
| Rank | Hook | Cards / ads | Impr best / median | Oldest | Opening line (verbatim) | Visual | Cl/Rel/Nov/Spec/Cred | Type |
|---|---|---|---|---|---|---|---|---|
| 1 | **H3 Myth list** | 16 / 23 | 2 / 25 | 89 d | "Crunches, what do they really do…" | Brooke on a mat … | 5/5/3/4/4 | Contrarian truth + curiosity gap |
```
Then free sections: what the hook data says, visual pre-hooks and identical-audio pairs, which hooks to port first.

## breakdowns/modules.md

Generated: `write_modules_md.py`. Don't hand-edit; change signatures and regenerate.

## REPORT.md

Use these `## ` headings (the site routes on the words in them; the text after a colon is free):
```
# <Brand>: RMBC teardown of the <N> longest-running ads
<scope lines, links to breakdowns/, hooks.md, modules.md, module_table.csv>
## The short version
## Winning formats, ranked
| # | Format | Structure | Cards | Ads | Videos | Oldest | Impr best / median | Length | Verdict |
| 1 | **[A: <title>](breakdowns/A-<slug>.md)** | H(1–3) → B1 → C1 | **25** | … | **The control.** … |
## One-screen cards
## The account-level UMP and UMS
## Patterns across formats
## The funnel
## Format A as a template
## Port notes: <the user's offer>
## Method, checks and limits
## Knowledge-base sources (ecom sauce)
```
Separate sections with `---`. The format cell must be a link to the breakdown file and start with the letter.

**The funnel section.** Quiz funnels often teach the mechanism more openly than the ads do, so read the whole
`quiz.txt` and write:
- the screen sequence by type: question, mirror (repeats her answer back), education (quote the claims and
  citations), founder letter, social proof, result (BMI, body type), prediction graph, event or deadline question,
  loading screen, micro-commitments (button labels like "THAT EXPLAINS A LOT"), gate (email), price;
- where the UMP and UMS are taught, verbatim;
- what the questions reveal about the avatar (they are the brand's own segmentation);
- the funnel versions the ad link redirected to (A/B tests);
- what wasn't captured (an email gate, the paywall).

The walker types dummy numbers into height and weight fields, so its BMI and prediction screens show nonsense
values. Describe what those screens do, not the numbers.

## site_config.json

```json
{
 "title": "<Brand>", "subtitle": "RMBC teardown of the 50 longest-running Meta ads",
 "scope": "Page <id> · US · active ads · read <date> · 50 longest-running cards (<min>–<max> days)",
 "overview_lede": "<one sentence on how the ads are built>",
 "big_idea": "…", "ump": "…", "ums": "…", "offer": "…",          (optional: the overview's idea cards)
 "port_headline": "…", "port_callout_label": "…",               (optional: callout on overview + port page)
 "hook_frames": {"H1": ["<ad id>", "0.5"]},                     (optional: frame per hook; else auto)
 "funnel_images": [["funnel/landing.png", "caption"]]           (optional: else every funnel/*.png)
}
```

## Quality bar

- **Compute every number you quote** (cards, ads, ranks, counts of stacked hooks) with a script over
  module_table.csv. Counting by eye produced several wrong numbers in the first teardown.
- Back every UMP/UMS claim with a verbatim line and the ad it came from.
- Describe visuals only from frames you actually looked at (contact sheets, spot frames inside the body).
- Impression rank is relative; the Ad Library shows no spend or conversions. Say what can't be concluded.
- Port notes: what transfers, what to swap, risks. Flag research claims as "verify before using in copy". Name the
  compliance risks that apply: Meta personal-attributes rule (never "As a <attribute>, you…"), before/after and
  health-claim rules, the FTC rule on fake or AI testimonials (in force since Oct 2024), substantiation.
- Notes, not scripts, unless the user asked for scripts (for scripts, use ecom sauce's `start_copy` flow).
