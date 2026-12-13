/* Click-through research site for an ad teardown. Data: window.DATA from build_site.py. No dependencies. */
(() => {
  "use strict";
  const D = window.DATA;
  const cfg = D.config;
  const main = document.getElementById("main");
  const side = document.getElementById("side");
  const tip = document.getElementById("tip");

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtT = (s) => { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); };
  const AD = Object.fromEntries(D.ads.map((a) => [a.id, a]));
  const MOD = D.modules;
  const FMT = Object.fromEntries(D.formats.map((f) => [f.id, f]));
  const byRank = [...D.ads].sort((a, b) => a.rank - b.rank);
  const TR_ADS = {};
  D.ads.forEach((a) => (TR_ADS[a.transcript] = TR_ADS[a.transcript] || []).push(a));
  const TYPES = [["hook", "Hook", "swapped per ad"], ["body", "Body", "shared script"], ["close", "Close", "shared script"]];
  const count = (t) => Object.values(MOD).filter((m) => m.type === t).length;
  const stripA = (h) => String(h || "").replace(/<\/?a\b[^>]*>/g, "");

  // ---------- small pieces ----------
  const modTip = (id) => `<b>${id} · ${esc(MOD[id].name)}</b>`;
  const chip = (id, label) => MOD[id] ? `<a class="chip ${MOD[id].type}" href="#/module/${id}" data-tip="${esc(modTip(id))}">${esc(label || id)}</a>` : esc(id);
  const chipSpan = (id) => MOD[id] ? `<span class="chip ${MOD[id].type}">${id}</span>` : esc(id);
  const seqChips = (seq, span) => `<span class="chips">${seq.map((m) => (span ? chipSpan(m.id) : chip(m.id))).join('<span class="arr">→</span>')}</span>`;
  const fmtTip = (f) => esc(`<b>Format ${f}</b><br>${esc(FMT[f] ? FMT[f].title : "")}`);
  const badge = (f, lg) => `<a class="badge${lg ? " lg" : ""}" href="#/format/${f}" data-tip="${fmtTip(f)}">${f}</a>`;
  const badgeSpan = (f) => `<span class="badge" data-tip="${fmtTip(f)}">${f}</span>`;
  const thumb = (a) => a.frames[0] ? `<img class="tl-thumb" loading="lazy" src="${a.frames[0]}" alt="">` : `<span class="tl-thumb"></span>`;
  const tile = (v, k, s) => `<div class="tile"><div class="v">${v}</div><div class="k">${k}</div>${s ? `<div class="s">${s}</div>` : ""}</div>`;
  const legend = () => `<div class="legend">${TYPES.map(([t, l, d]) => `<span><i style="background:var(--${t})"></i>${l} <span style="color:var(--muted)">(${d})</span></span>`).join("")}<span><i style="background:var(--surface-3)"></i>Video length</span></div>`;
  const stripFirst = (html, tag) => html.replace(new RegExp(`^\\s*<${tag}[^>]*>.*?</${tag}>`), "");
  const page = (inner) => `<div class="page">${inner}</div>`;

  // ---------- timeline (every ad as script blocks on one time axis) ----------
  function timeline(list, o = {}) {
    if (!list.length) return `<p class="empty">No ads match.</p>`;
    const max = o.max || D.meta.max_len;
    const step = max > 150 ? 30 : 15;
    const tk = [];
    for (let t = 0; t <= max; t += step) tk.push(t);
    const pct = (t) => (100 * t / max).toFixed(3);
    const axis = `<div class="tl-axis"><div></div><div class="tl-axis-track">${tk.map((t) => `<span style="left:${pct(t)}%">${fmtT(t)}</span>`).join("")}</div></div>`;
    const grid = `<div class="tl-grid">${tk.map((t) => `<i style="left:${pct(t)}%"></i>`).join("")}</div>`;
    const rows = list.map((a) => {
      const segs = a.seq.map((m) => {
        const mod = MOD[m.id];
        const end = Math.min(m.end, a.len);
        const dim = o.highlight && m.id !== o.highlight ? " dim" : "";
        const t = `<b>${m.id} · ${esc(mod.name)}</b><br>${fmtT(m.start)}–${fmtT(end)} · ${m.words} words<br><span class="m">Ad #${a.rank} · ${a.id} · click to play from here</span>`;
        return `<span class="seg ${mod.type}${dim}" style="left:${pct(m.start)}%;width:calc(${pct(Math.max(0, end - m.start))}% - 2px)" data-ad="${a.id}" data-t="${m.start}" data-tip="${esc(t)}">${m.id}</span>`;
      }).join("");
      return `<a class="tl-row" href="#/ad/${a.id}">` +
        `<span class="tl-label"><span class="tl-rank">${a.rank}</span>${thumb(a)}<span class="tl-id mono">${a.id}</span>` +
        `<span class="tl-meta">${badgeSpan(a.format)}<span class="d">${a.days}d · #${a.impr}</span></span></span>` +
        `<span class="tl-track"><span class="tl-len" style="width:${pct(a.len)}%" data-tip="${esc(`Ad #${a.rank} runs ${fmtT(a.len)}`)}"></span>${segs}</span></a>`;
    }).join("");
    return `<div class="tl">${axis}<div class="tl-body">${grid}${rows}</div></div>`;
  }

  function fmtCard(f) {
    return `<a class="card fmt-card" href="#/format/${f.id}">
      <div class="top"><span class="badge lg">${f.id}</span><span class="rk">#${f.rank} format</span></div>
      <h3>${esc(f.title)}</h3>
      <div class="struct mono">${esc(f.structure || "")}</div>
      <p class="verdict">${stripA(f.verdict)}</p>
      <div class="kv"><span><b>${f.cards}</b> of ${D.meta.top_cards} ads</span><span><b>${f.ads}</b> incl. duplicates</span><span>best impr <b>#${f.impr_best}</b></span><span><b>${f.oldest}</b> days</span><span>${fmtT(f.len_min)}–${fmtT(f.len_max)}</span></div>
      <div class="meter" data-tip="${esc(`${f.cards} of the ${D.meta.top_cards} longest-running ads`)}"><i style="width:${(100 * f.cards / D.meta.top_cards).toFixed(1)}%"></i></div>
    </a>`;
  }

  // ---------- pages ----------
  function overview() {
    const m = D.meta;
    return page(`
      <div class="crumb">${esc(cfg.scope)}</div>
      <h1 class="title">${esc(cfg.title)}: ${esc(cfg.subtitle)}</h1>
      <p class="lede">${esc(cfg.overview_lede || "Every ad as script blocks on one time axis.")} Click an ad row to watch it with its transcript, or click a coloured block to play from that point.</p>
      <div class="tiles">
        ${tile(m.top_cards, "ads analysed", `${m.top_ads} counting duplicates · ${m.active_cards} active on the page`)}
        ${tile(m.oldest + " days", "longest running", `youngest in the set: ${m.youngest} days`)}
        ${tile(m.modules, "script blocks", `${count("hook")} hooks · ${count("body")} bodies · ${count("close")} closes`)}
        ${tile(D.formats.length, "formats", `${D.formats[0].id} is the control: ${D.formats[0].cards} of ${m.top_cards} ads`)}
        ${tile(m.transcripts, "transcripts", "local whisper, large-v3-turbo")}
      </div>
      ${cfg.big_idea ? `<h2 class="sec">The idea</h2>
      <div class="idea">
        <div class="card big"><h3>Big idea</h3><p>${esc(cfg.big_idea)}</p></div>
        <div class="card"><h3>UMP: why it isn't working</h3><p>${esc(cfg.ump)}</p></div>
        <div class="card"><h3>UMS: what works instead</h3><p>${esc(cfg.ums)}</p></div>
        <div class="card"><h3>Offer</h3><p>${esc(cfg.offer)}</p></div>
      </div>` : ""}
      ${cfg.port_headline ? `<div class="callout"><b>For your offer</b>${esc(cfg.port_headline)} <a href="#/port">Port notes →</a></div>` : ""}
      <h2 class="sec">Winning formats, ranked <span class="aside">by reach, age and current delivery · <a href="#/formats">all formats →</a></span></h2>
      <div class="fmt-grid">${D.formats.map(fmtCard).join("")}</div>
      <h2 class="sec">Every ad as script blocks <span class="aside">sorted by days running · <a href="#/ads">sort, filter or switch to a table →</a></span></h2>
      ${legend()}
      <div style="height:8px"></div>
      ${timeline(byRank)}
      <h2 class="sec">The short version</h2>
      <div class="prose">${stripFirst(D.pages.short || "", "h2")}</div>`);
  }

  function adsPage(q) {
    const f = q.get("f") || "", sort = q.get("sort") || "days", view = q.get("view") || "timeline";
    const sorters = {
      days: (a, b) => a.rank - b.rank, impr: (a, b) => a.impr - b.impr,
      format: (a, b) => a.format.localeCompare(b.format) || a.rank - b.rank, len: (a, b) => b.len - a.len,
    };
    const list = D.ads.filter((a) => !f || a.format === f).sort(sorters[sort] || sorters.days);
    const link = (k, v) => { const p = new URLSearchParams(q); v ? p.set(k, v) : p.delete(k); const s = p.toString(); return "#/ads" + (s ? "?" + s : ""); };
    const fchips = [["", "All", D.ads.length], ...D.formats.map((x) => [x.id, x.id, x.cards])]
      .map(([id, lab, n]) => `<a class="${f === id ? "on" : ""}" href="${link("f", id)}"${id ? ` data-tip="${fmtTip(id)}"` : ""}>${lab} <span style="opacity:.55">${n}</span></a>`).join("");
    const sorts = [["days", "Days running"], ["impr", "Impression rank"], ["format", "Format"], ["len", "Length"]]
      .map(([k, l]) => `<a class="${sort === k ? "on" : ""}" href="${link("sort", k === "days" ? "" : k)}">${l}</a>`).join("");
    const views = [["timeline", "Timeline"], ["table", "Table"]]
      .map(([k, l]) => `<a class="${view === k ? "on" : ""}" href="${link("view", k === "timeline" ? "" : k)}">${l}</a>`).join("");
    const body = view === "table" ? adsTable(list, sort, link) : `${legend()}<div style="height:8px"></div>${timeline(list)}`;
    return page(`
      <h1 class="title">All ${list.length === D.ads.length ? "" : list.length + " of "}${D.ads.length} ads</h1>
      <p class="lede">The ${D.meta.top_cards} longest-running cards. "Impression rank" is the card's place when the Ad Library sorts all ${D.meta.active_cards} active cards by impressions: a relative signal, not a count.</p>
      <div class="controls">
        <span><span class="ctl-label">Format</span><span class="seg-ctl">${fchips}</span></span>
        <span><span class="ctl-label">Sort</span><span class="seg-ctl">${sorts}</span></span>
        <span><span class="ctl-label">View</span><span class="seg-ctl">${views}</span></span>
      </div>
      ${body}`);
  }

  function adsTable(list, sort, link) {
    const th = (k, label, cls = "") => `<th class="${cls}">${k ? `<a class="${sort === k ? "on" : ""}" href="${link("sort", k === "days" ? "" : k)}">${label}</a>` : label}</th>`;
    const rows = list.map((a) => `<tr data-href="#/ad/${a.id}">
      <td class="num">${a.rank}</td><td>${thumb(a)}</td><td class="mono"><a href="#/ad/${a.id}">${a.id}</a></td>
      <td>${badge(a.format)}</td><td class="num">${a.days}</td><td class="num">#${a.impr}</td><td class="num">${a.collation}</td>
      <td class="num">${fmtT(a.len)}</td><td>${seqChips(a.seq)}</td></tr>`).join("");
    return `<div class="table-wrap"><table class="data"><thead><tr>
      ${th("days", "#", "num")}${th("", "")}${th("", "Ad")}${th("format", "Format")}${th("days", "Days", "num")}${th("impr", "Impr rank", "num")}${th("", "Ads in card", "num")}${th("len", "Length", "num")}${th("", "Script blocks")}
      </tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  function highlight(escaped, term) {
    if (!term) return escaped;
    const reEsc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const t = esc(term.trim());
    const re = new RegExp(reEsc(t), "gi");
    if (re.test(escaped)) return escaped.replace(re, (m) => `<mark>${m}</mark>`);
    const words = t.split(/\s+/).filter((w) => w.length > 1).map(reEsc);
    return words.length ? escaped.replace(new RegExp(`(${words.join("|")})`, "gi"), "<mark>$1</mark>") : escaped;
  }

  function adPage(id, q) {
    const a = AD[id];
    if (!a) return notFound();
    const i = byRank.indexOf(a), prev = byRank[i - 1], next = byRank[i + 1];
    const segs = D.transcripts[a.transcript] || [];
    const hl = q.get("hl") || "";
    const partner = a.transcript.replace(/^ad-/, "");
    const srcNote = a.via === "same video"
      ? `This card reuses the same video file as <a href="#/ad/${partner}">${partner}</a>.`
      : a.via === "identical audio"
        ? `Its own visual cut, but the audio is byte-identical to <a href="#/ad/${partner}">${partner}</a>, so the transcript is shared.`
        : "";
    const pct = (t) => (100 * t / a.len).toFixed(3);
    const bar = a.seq.map((m) => {
      const mod = MOD[m.id], end = Math.min(m.end, a.len), w = 100 * (end - m.start) / a.len;
      const t = `<b>${m.id} · ${esc(mod.name)}</b><br>${fmtT(m.start)}–${fmtT(end)} · ${m.words} words<br><span class="m">click to play from here</span>`;
      const short = mod.name.split(/[:(,]/)[0];
      return `<span class="seg ${mod.type}" style="left:${pct(m.start)}%;width:calc(${pct(Math.max(0, end - m.start))}% - 2px)" data-ad="${a.id}" data-t="${m.start}" data-tip="${esc(t)}">${m.id}${w > 16 ? " · " + esc(short) : ""}</span>`;
    }).join("");
    const step = a.len > 150 ? 30 : 15, tk = [];
    for (let t = 0; t <= a.len; t += step) tk.push(t);
    let cur, tr = "";
    segs.forEach((s, k) => {
      const mid = s[3];
      if (k === 0 || mid !== cur) {
        cur = mid;
        const m = mid && MOD[mid], sq = a.seq.find((x) => x.id === mid);
        tr += `<div class="tr-mod ${m ? m.type : ""}">${m ? chip(mid) + " " + esc(m.name) : "Before the first tagged block"}<span class="r">${sq ? `${fmtT(sq.start)}–${fmtT(Math.min(sq.end, a.len))} · ${sq.words} words` : ""}</span></div>`;
      }
      tr += `<button class="tr-line" type="button" data-t="${s[0]}"><span class="t">${fmtT(s[0])}</span><span>${highlight(esc(s[2]), hl)}</span></button>`;
    });
    const media = a.videos.length
      ? `<video id="vid" controls playsinline preload="metadata" src="${a.videos[0]}"></video>` +
        (a.videos[1] ? `<div class="note">This card also runs a second cut. <a href="#" class="swap" data-src="${a.videos[1]}">Play cut 2</a></div>` : "")
      : `<div class="note">Video not downloaded on this machine; frames only.</div>`;
    const frames = a.frames.map((f) => `<img src="${f}" alt="" loading="lazy" data-t="${(f.match(/-([\d.]+)\.jpg$/) || [])[1] || 0}" data-tip="${esc("Frame at " + ((f.match(/-([\d.]+)\.jpg$/) || [])[1] || "?") + " s · click to play from here")}">`).join("");
    return page(`
      <div class="crumb"><a href="#/ads">All ads</a> / <a href="#/format/${a.format}">Format ${a.format}</a> / #${a.rank}</div>
      <div class="ad-head">
        <h1 class="title" style="margin:0">Ad #${a.rank} <span class="mono" style="font-size:.55em;color:var(--muted);font-weight:500">${a.id}</span></h1>
        ${badge(a.format, true)}
        <div class="ad-nav">
          ${prev ? `<a class="btn" href="#/ad/${prev.id}" data-tip="Previous ad (← key)">← #${prev.rank}</a>` : ""}
          ${next ? `<a class="btn" href="#/ad/${next.id}" data-tip="Next ad (→ key)">#${next.rank} →</a>` : ""}
          <a class="btn" href="${esc(a.url)}" target="_blank" rel="noopener">Ad Library ↗</a>
        </div>
      </div>
      <div class="ad-grid">
        <div class="ad-media">${media}<div class="frames">${frames}</div></div>
        <div>
          <div class="facts">
            <div class="fact"><div class="k">Days running</div><div class="v">${a.days}</div></div>
            <div class="fact"><div class="k">Impression rank</div><div class="v">#${a.impr}</div></div>
            <div class="fact"><div class="k">Ads in card</div><div class="v">${a.collation}</div></div>
            <div class="fact"><div class="k">Length</div><div class="v">${fmtT(a.len)}</div></div>
          </div>
          <h2 class="sec" style="margin-top:4px">Script blocks <span class="aside">click a block to play from it</span></h2>
          <div class="bar" id="bar"><span class="tl-len" style="width:100%"></span>${bar}<span class="ph" id="ph"></span></div>
          <div class="bar-axis">${tk.map((t) => `<span style="left:${pct(t)}%">${fmtT(t)}</span>`).join("")}</div>
          <div style="margin-top:10px">${seqChips(a.seq)} <span style="color:var(--muted);font-size:13px;margin-left:6px">${a.seq.map((m) => esc(MOD[m.id].name.split(/[:(]/)[0].trim())).join(" → ")}</span></div>
          ${srcNote ? `<div class="note">${srcNote}</div>` : ""}
          <h2 class="sec">Transcript <span class="aside">click a line to play from it · whisper large-v3-turbo</span></h2>
          <div class="tr" id="tr">${tr || '<p class="empty" style="padding:12px 14px">No transcript.</p>'}</div>
          <details class="more"><summary>Ad details</summary>
            <dl class="meta-list">
              <dt>Started</dt><dd>${esc(a.start)}</dd>
              <dt>Headline</dt><dd>${esc(a.title)}</dd>
              <dt>CTA</dt><dd>${esc(a.cta)}</dd>
              <dt>Landing</dt><dd><a href="${esc(a.landing)}" target="_blank" rel="noopener">${esc(a.landing)}</a></dd>
              <dt>Transcript</dt><dd><a href="../transcripts/${a.transcript}.txt" target="_blank">${a.transcript}.txt</a> · <a href="../transcripts/${a.transcript}.srt" target="_blank">.srt</a></dd>
              <dt>Video file</dt><dd>${a.videos.map((v) => `<a href="${v}" target="_blank">${v.split("/").pop()}</a>`).join(" · ") || "—"}</dd>
            </dl>
          </details>
        </div>
      </div>`);
  }

  function mountAd(a, q) {
    if (!a) return;
    const v = document.getElementById("vid"), tr = document.getElementById("tr"), ph = document.getElementById("ph");
    const lines = [...tr.querySelectorAll(".tr-line")];
    const starts = lines.map((l) => +l.dataset.t);
    let active = -1;
    const sync = () => {
      if (!v) return;
      const t = v.currentTime;
      let k = -1;
      for (let i = 0; i < starts.length; i++) { if (starts[i] <= t + 0.05) k = i; else break; }
      if (k !== active) {
        if (lines[active]) lines[active].classList.remove("active");
        if (lines[k]) {
          lines[k].classList.add("active");
          const el = lines[k];
          if (el.offsetTop < tr.scrollTop + 44 || el.offsetTop > tr.scrollTop + tr.clientHeight - 60)
            tr.scrollTo({ top: el.offsetTop - tr.clientHeight / 3, behavior: "smooth" });
        }
        active = k;
      }
      ph.style.display = "block";
      ph.style.left = Math.min(100, 100 * t / a.len) + "%";
    };
    tr.addEventListener("click", (e) => {
      const b = e.target.closest(".tr-line");
      if (b && !e.target.closest("a")) seek(+b.dataset.t);
    });
    main.querySelectorAll(".frames img").forEach((img) => img.addEventListener("click", () => seek(+img.dataset.t)));
    const sw = main.querySelector(".swap");
    if (sw && v) sw.addEventListener("click", (e) => { e.preventDefault(); v.src = sw.dataset.src; v.play().catch(() => {}); sw.closest(".note").textContent = "Playing cut 2."; });
    if (v) {
      v.addEventListener("timeupdate", sync);
      v.addEventListener("seeked", sync);
      const t0 = parseFloat(q.get("t"));
      if (!isNaN(t0)) {
        const go = () => { v.currentTime = t0; sync(); };
        v.readyState >= 1 ? go() : v.addEventListener("loadedmetadata", go, { once: true });
      }
    }
    const mk = tr.querySelector("mark");
    if (mk) { const line = mk.closest(".tr-line"); tr.scrollTo({ top: line.offsetTop - tr.clientHeight / 3 }); }
  }

  function seek(t) {
    const v = document.getElementById("vid");
    if (!v) return;
    const go = () => { v.currentTime = t; v.play().catch(() => {}); };
    v.readyState >= 1 ? go() : v.addEventListener("loadedmetadata", go, { once: true });
  }

  function formatsPage() {
    return page(`
      <h1 class="title">Winning formats</h1>
      <p class="lede">A format is a shared body and close with swappable hooks in front. Ranked by how many of the 50 longest-running ads use it, how long they've run, and where they sit on the page's impression ranking.</p>
      <div class="fmt-grid">${D.formats.map(fmtCard).join("")}</div>
      <h2 class="sec">One-screen cards</h2>
      <div class="prose">${stripFirst(D.pages.cards || "", "h2")}</div>
      <details class="more"><summary>Ranking table and signals</summary><div class="prose wide">${stripFirst(D.pages.ranked || "", "h2")}</div></details>`);
  }

  function formatPage(x) {
    const f = FMT[x];
    if (!f) return notFound();
    const list = f.ad_ids.map((id) => AD[id]).sort((a, b) => a.rank - b.rank);
    const i = D.formats.indexOf(f), prev = D.formats[i - 1], next = D.formats[i + 1];
    return page(`
      <div class="crumb"><a href="#/formats">Formats</a> / ${f.id}</div>
      <div class="ad-head"><span class="badge lg">${f.id}</span><h1 class="title" style="margin:0">${esc(f.title)}</h1>
        <div class="ad-nav">${prev ? `<a class="btn" href="#/format/${prev.id}">← ${prev.id}</a>` : ""}${next ? `<a class="btn" href="#/format/${next.id}">${next.id} →</a>` : ""}</div></div>
      <p class="lede" style="margin-top:10px"><span class="mono">${esc(f.structure || "")}</span><br>${stripA(f.verdict || "")}</p>
      <div class="tiles">
        ${tile(f.cards, "of the 50 ads", `${f.ads} counting duplicates`)}
        ${tile(f.videos, "distinct videos", "")}
        ${tile(f.oldest + " d", "oldest", "")}
        ${tile("#" + f.impr_best, "best impression rank", `median #${f.impr_median}`)}
        ${tile(fmtT(f.len_median), "median length", `${fmtT(f.len_min)}–${fmtT(f.len_max)}`)}
      </div>
      <h2 class="sec">The ads <span class="aside">click a row to watch, a block to jump in</span></h2>
      ${legend()}<div style="height:8px"></div>
      ${timeline(list)}
      <h2 class="sec">Breakdown</h2>
      <div class="prose">${f.html}</div>`);
  }

  function grades(g) {
    if (!g) return "";
    const L = ["Clarity", "Relevance", "Novelty", "Specificity", "Credibility"];
    return `<div class="grades" data-tip="${esc("My 1–5 grades on the KB hook rubric")}">${g.map((n, k) => `<span>${L[k]}</span><span class="pips">${[1, 2, 3, 4, 5].map((p) => `<i class="${p <= n ? "on" : ""}"></i>`).join("")}</span><span class="n">${n}</span>`).join("")}</div>`;
  }

  function hooksPage() {
    const hooks = Object.values(MOD).filter((m) => m.type === "hook").sort((a, b) => (a.hook_rank || 99) - (b.hook_rank || 99));
    const cards = hooks.map((h) => `<a class="card hook-card" href="#/module/${h.id}">
      <div class="img">${h.thumb ? `<img loading="lazy" src="${h.thumb}" alt="">` : ""}<span class="chip hook">${h.id}</span><span class="hr">#${h.hook_rank || "–"}</span></div>
      <div class="bd"><h3>${esc(h.name)}</h3>
        <div class="kv"><span><b>${h.cards || 0}</b> ads</span><span><b>${h.ads || 0}</b> incl. dupes</span><span>best impr <b>#${h.impr_best ?? "–"}</b></span><span>${h.oldest || "–"}d</span></div>
        <div class="q">“${esc(h.opening || h.text)}”</div>
        ${grades(h.grade)}
        <div class="ty">${stripA(h.hook_type || "")}</div>
      </div></a>`).join("");
    return page(`
      <h1 class="title">Hook library</h1>
      <p class="lede">${hooks.length} hooks across the ${D.meta.top_cards} ads, ranked by reach, current delivery and age. Open one to read it word for word and see every ad that runs it.</p>
      <div class="hook-grid">${cards}</div>
      <h2 class="sec">Hook notes</h2>
      <div class="prose wide">${D.pages.hooks}</div>`);
  }

  function modulesPage() {
    const groups = [["body", "Bodies", "The shared persuasion engines"], ["close", "Closes", "The shared CTA blocks"], ["hook", "Hooks", "Swapped into the first 10–60 seconds"]];
    const row = (m) => `<a class="card mod-row" href="#/module/${m.id}">${chipSpan(m.id)}
      <span style="min-width:0"><div class="nm">${esc(m.name)}</div><div class="tx">${esc(m.text || "")}</div></span>
      <span class="st">${m.cards || 0} ads · ${m.ads || 0} incl. dupes<br>best impr #${m.impr_best ?? "–"}</span></a>`;
    return page(`
      <h1 class="title">Script blocks</h1>
      <p class="lede">Every ad in the top 50 is a sequence of these ${D.meta.modules} blocks. Open one to read it word for word and see every ad that uses it.</p>
      ${groups.map(([t, l, d]) => {
        const ms = Object.values(MOD).filter((m) => m.type === t).sort((a, b) => (b.cards || 0) - (a.cards || 0));
        return `<h2 class="sec">${l} <span class="aside">${d}</span></h2><div class="mod-list">${ms.map(row).join("")}</div>`;
      }).join("")}`);
  }

  function modulePage(id) {
    const m = MOD[id];
    if (!m) return notFound();
    const list = (m.ad_ids || []).map((x) => AD[x]).sort((a, b) => a.rank - b.rank);
    const st = (m.range || "").split("–")[0].split(":");
    const t0 = st.length === 2 ? +st[0] * 60 + +st[1] : 0;
    const kind = { hook: "Hook: swapped into the opening", body: "Body: shared script", close: "Close: shared CTA" }[m.type];
    const head = m.type === "hook" && m.thumb
      ? `<div class="two"><img src="${m.thumb}" alt="" style="border-radius:var(--radius);border:1px solid var(--hair)">
          <div>${grades(m.grade)}<p style="margin:14px 0 6px"><b>Type:</b> ${m.hook_type || ""}</p><p style="margin:0;color:var(--ink-2)"><b style="color:var(--ink)">On screen:</b> ${m.visual || ""}</p></div></div>`
      : "";
    return page(`
      <div class="crumb"><a href="${m.type === "hook" ? "#/hooks" : "#/modules"}">${m.type === "hook" ? "Hook library" : "Script blocks"}</a> / ${id}</div>
      <div class="ad-head"><span class="chip ${m.type}" style="height:30px;font-size:15px;padding:0 10px">${id}</span><h1 class="title" style="margin:0">${esc(m.name)}</h1></div>
      <p class="lede" style="margin-top:10px">${kind}. Used in <b>${m.cards || 0}</b> of the 50 ads (${m.ads || 0} counting duplicates)${m.impr_best ? ` · best impression rank #${m.impr_best}, median #${m.impr_median}` : ""}${m.oldest ? ` · oldest ${m.oldest} days` : ""}.</p>
      ${head}
      <h2 class="sec">Word for word</h2>
      <div class="verbatim ${m.type}">${esc(m.text || "")}</div>
      <div style="font-size:13px;color:var(--muted)">${m.source ? `From <a href="#/ad/${m.source}?t=${t0}">ad ${m.source}</a> at ${esc(m.range)} · play it there` : ""}${m.note ? `<div class="note">${esc(m.note)}</div>` : ""}</div>
      <h2 class="sec">Ads using it <span class="aside">this block highlighted</span></h2>
      ${legend()}<div style="height:8px"></div>
      ${timeline(list, { highlight: id })}`);
  }

  const T = (k, dflt) => (D.titles && D.titles[k]) || dflt;
  const SECTIONS = {
    mechanism: { title: T("mechanism", "Mechanism: UMP and UMS"), lede: "The problem and solution mechanism the formats argue, set against the RMBC 04-3 formula.", keys: ["mechanism", "cards"] },
    patterns: { title: T("patterns", "Patterns across formats"), keys: ["patterns"] },
    funnel: { title: T("funnel", "The funnel"), lede: `Where the ${D.meta.top_cards} ads send people.`, keys: ["funnel"], extra: funnelExtra },
    template: { title: T("template", "Template"), lede: "The control, turned into a reusable outline with timings and word budgets.", keys: ["template"] },
    port: { title: T("port", "Port notes"), keys: ["port"], pre: () => (cfg.port_headline ? `<div class="callout"><b>${esc(cfg.port_callout_label || "Already tested")}</b>${esc(cfg.port_headline)}</div>` : "") },
    method: { title: "Method and sources", keys: ["method", "sources"] },
    report: { title: "Full report", raw: () => D.pages.report },
  };

  function funnelExtra() {
    const F = D.funnel || { images: [], walks: [] };
    const shots = F.images.length ? `<h2 class="sec">Screens</h2><div class="shots">${F.images.map(([src, cap]) => `<figure><a href="../${src}" target="_blank"><img src="../${src}" alt="" loading="lazy"></a><figcaption>${esc(cap)}</figcaption></figure>`).join("")}</div>` : "";
    const walks = F.walks.map((w) => `
      <h2 class="sec">Quiz, screen by screen <span class="aside">${w.steps.length} screens · started from <a href="${esc(w.landing)}" target="_blank" rel="noopener">${esc(w.landing)}</a>${w.stops.length ? " · walker stopped: " + esc(w.stops[w.stops.length - 1]) : ""}</span></h2>
      <div class="walk">${w.steps.map((st, i) => `<div class="card step">
        ${st.img ? `<a href="../${st.img}" target="_blank"><img src="../${st.img}" alt="" loading="lazy"></a>` : "<div></div>"}
        <div><div class="step-h"><span class="badge">${i + 1}</span><span class="mono">${esc(st.url.replace(/^https?:\/\//, ""))}</span></div><div class="step-t">${esc(st.text)}</div></div></div>`).join("")}
        ${w.email_img ? `<div class="card step"><a href="../${w.email_img}" target="_blank"><img src="../${w.email_img}" alt="" loading="lazy"></a><div><div class="step-h"><span class="badge">✉</span>Email gate</div><div class="step-t">The walker stops here rather than typing an address into a real signup form.</div></div></div>` : ""}
      </div>`).join("");
    return shots + walks + `<h2 class="sec">The ad caption <span class="aside">the most common one in the set</span></h2><div class="card caption-box">${esc(D.caption)}</div>`;
  }

  function sectionPage(key) {
    const s = SECTIONS[key];
    const html = s.raw ? s.raw() : s.keys.map((k, i) => (i === 0 ? stripFirst(D.pages[k] || "", "h2") : D.pages[k] || "")).join("");
    return page(`
      <h1 class="title">${esc(s.title)}</h1>
      ${s.lede ? `<p class="lede">${esc(s.lede)}</p>` : ""}
      ${s.pre ? s.pre() : ""}
      <div class="prose${key === "report" ? "" : ""}">${html}</div>
      ${s.extra ? s.extra() : ""}`);
  }

  function searchPage(q) {
    const term = (q.get("q") || "").trim();
    const head = `<h1 class="title">Search transcripts</h1>`;
    if (!term) return page(`${head}<p class="lede">Type in the search box: a phrase ("holds on tighter") or words ("cortisol menopause").</p>`);
    const low = term.toLowerCase(), words = low.split(/\s+/).filter(Boolean);
    const hits = [];
    for (const [name, segs] of Object.entries(D.transcripts)) {
      const ads = (TR_ADS[name] || []).slice().sort((a, b) => a.rank - b.rank);
      if (!ads.length) continue;
      const lines = segs.filter((s) => { const t = s[2].toLowerCase(); return t.includes(low) || words.every((w) => t.includes(w)); });
      if (lines.length) hits.push({ ads, lines });
    }
    hits.sort((a, b) => a.ads[0].rank - b.ads[0].rank);
    const nLines = hits.reduce((n, h) => n + h.lines.length, 0), nAds = hits.reduce((n, h) => n + h.ads.length, 0);
    const out = hits.map((h) => {
      const a0 = h.ads[0];
      const adsHtml = h.ads.map((a) => `<a href="#/ad/${a.id}" class="pill">#${a.rank} <span class="mono">${a.id}</span> ${badgeSpan(a.format)}</a>`).join("");
      const lines = h.lines.map((s) => `<a class="ln" href="#/ad/${a0.id}?t=${s[0]}&hl=${encodeURIComponent(term)}"><span class="t">${fmtT(s[0])}</span><span>${s[3] ? chipSpan(s[3]) + " " : ""}${highlight(esc(s[2]), term)}</span></a>`).join("");
      return `<div class="card hit"><div class="hit-h">${adsHtml}</div>${lines}</div>`;
    }).join("");
    return page(`${head}<p class="lede">${nLines} matching line${nLines === 1 ? "" : "s"} for “${esc(term)}” across ${hits.length} transcript${hits.length === 1 ? "" : "s"} (${nAds} ads).</p>${out || '<p class="empty">No matches.</p>'}`);
  }

  const notFound = () => page(`<h1 class="title">Not found</h1><p><a href="#/">Back to the overview</a></p>`);

  // ---------- links inside rendered write-ups ----------
  const RE = /\b(\d{15,17})\b|\b([HBC]\d{1,2})\b|\bFormat ([A-Z])\b/g;
  function linkify(root) {
    root.querySelectorAll('a[href*="facebook.com/ads/library/?id="]').forEach((a) => {
      const id = a.textContent.trim();
      if (!AD[id]) return;
      a.href = "#/ad/" + id; a.removeAttribute("target"); a.classList.add("int-ad");
      const ext = document.createElement("a");
      ext.href = "https://www.facebook.com/ads/library/?id=" + id; ext.target = "_blank"; ext.rel = "noopener";
      ext.className = "ext"; ext.title = "Open in the Ad Library";
      a.after(ext);
    });
    root.querySelectorAll('a[target="_blank"]').forEach((a) => { if (/^https?:/.test(a.getAttribute("href"))) a.classList.add("ext"); });
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: (n) => (n.parentElement.closest("a,code,pre,mark") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
    });
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach((n) => {
      const s = n.nodeValue;
      RE.lastIndex = 0;
      if (!RE.test(s)) return;
      RE.lastIndex = 0;
      const frag = document.createDocumentFragment();
      let last = 0, m;
      while ((m = RE.exec(s))) {
        let href = null, cls = "";
        if (m[1] && AD[m[1]]) { href = "#/ad/" + m[1]; cls = "int-ad"; }
        else if (m[2] && MOD[m[2]]) { href = "#/module/" + m[2]; cls = "int-mod"; }
        else if (m[3] && FMT[m[3]]) { href = "#/format/" + m[3]; }
        if (!href) continue;
        frag.append(s.slice(last, m.index));
        const a = document.createElement("a");
        a.href = href; a.className = cls; a.textContent = m[0];
        if (m[2]) a.dataset.tip = modTip(m[2]);
        frag.append(a);
        last = m.index + m[0].length;
      }
      frag.append(s.slice(last));
      n.replaceWith(frag);
    });
  }

  // ---------- shell ----------
  function buildNav() {
    const fsub = D.formats.map((f) => `<a class="sub" href="#/format/${f.id}" data-r="format/${f.id}" data-tip="${esc(`<b>Format ${f.id}</b><br>${esc(f.title)}`)}"><span class="badge">${f.id}</span><span class="tt">${esc(f.title)}</span><span class="n">${f.cards}</span></a>`).join("");
    side.innerHTML = `
      <div class="brand"><a href="#/"><div class="brand-title">${esc(cfg.title)}</div><div class="brand-sub">${esc(cfg.subtitle)}</div></a></div>
      <form class="search" id="sform" role="search"><input id="sq" type="search" placeholder="Search transcripts…" aria-label="Search transcripts" autocomplete="off"></form>
      <nav>
        <div class="grp"><div class="grp-t">Research</div>
          <a href="#/" data-r="">Overview</a>
          <a href="#/ads" data-r="ads">All ads<span class="n">${D.ads.length}</span></a>
          <a href="#/formats" data-r="formats">Formats<span class="n">${D.formats.length}</span></a>
          ${fsub}
          <a href="#/hooks" data-r="hooks">Hook library<span class="n">${count("hook")}</span></a>
          <a href="#/modules" data-r="modules">Script blocks<span class="n">${D.meta.modules}</span></a>
        </div>
        <div class="grp"><div class="grp-t">Analysis</div>
          <a href="#/mechanism" data-r="mechanism">Mechanism (UMP / UMS)</a>
          <a href="#/patterns" data-r="patterns">Patterns</a>
          <a href="#/funnel" data-r="funnel">Funnel</a>
          <a href="#/template" data-r="template">Template</a>
        </div>
        <div class="grp"><div class="grp-t">Your offer</div>
          <a href="#/port" data-r="port">Port notes</a>
        </div>
        <div class="grp"><div class="grp-t">Reference</div>
          <a href="#/method" data-r="method">Method and sources</a>
          <a href="#/report" data-r="report">Full report</a>
        </div>
      </nav>
      <div class="side-foot"><button class="btn" id="theme" type="button"></button></div>`;
    const sq = document.getElementById("sq");
    let timer;
    const go = (replace) => {
      const v = sq.value.trim();
      const h = "#/search?q=" + encodeURIComponent(v);
      if (replace && location.hash.startsWith("#/search")) { history.replaceState(null, "", h); render(); } else location.hash = h;
    };
    document.getElementById("sform").addEventListener("submit", (e) => { e.preventDefault(); go(false); });
    sq.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => { if (sq.value.trim().length > 1) go(true); }, 250); });
    const tb = document.getElementById("theme");
    const label = () => { const t = document.documentElement.dataset.theme; tb.textContent = t === "dark" ? "☾ Dark" : t === "light" ? "☀ Light" : "◐ System theme"; };
    tb.addEventListener("click", () => {
      const t = document.documentElement.dataset.theme;
      const nxt = !t ? "light" : t === "light" ? "dark" : "";
      if (nxt) document.documentElement.dataset.theme = nxt; else delete document.documentElement.dataset.theme;
      try { nxt ? localStorage.setItem("theme", nxt) : localStorage.removeItem("theme"); } catch (e) {}
      label();
    });
    label();
  }

  function route() {
    const h = location.hash.slice(1) || "/";
    const [p, qs] = h.split("?");
    return { parts: p.split("/").filter(Boolean).map(decodeURIComponent), q: new URLSearchParams(qs || "") };
  }

  let lastKey = null;
  function render() {
    const { parts, q } = route();
    const [a, b] = parts;
    tip.style.display = "none";
    let html, mount = null, title = "Overview", navKey = a || "";
    if (!a) html = overview();
    else if (a === "ads") { html = adsPage(q); title = "All ads"; }
    else if (a === "ad") { html = adPage(b, q); mount = () => mountAd(AD[b], q); navKey = "ads"; title = AD[b] ? `Ad #${AD[b].rank}` : "Ad"; }
    else if (a === "formats") { html = formatsPage(); title = "Formats"; }
    else if (a === "format") { html = formatPage(b); navKey = "format/" + b; title = "Format " + b; }
    else if (a === "hooks") { html = hooksPage(); title = "Hook library"; }
    else if (a === "modules") { html = modulesPage(); title = "Script blocks"; }
    else if (a === "module") { html = modulePage(b); navKey = MOD[b] && MOD[b].type === "hook" ? "hooks" : "modules"; title = b; }
    else if (a === "search") { html = searchPage(q); title = "Search"; const sq = document.getElementById("sq"); if (sq && document.activeElement !== sq) sq.value = q.get("q") || ""; }
    else if (SECTIONS[a]) { html = sectionPage(a); title = SECTIONS[a].title; }
    else html = notFound();
    main.innerHTML = html;
    main.querySelectorAll(".prose, .callout").forEach(linkify);
    if (mount) mount();
    side.querySelectorAll("nav a").forEach((x) => x.classList.toggle("on", x.dataset.r === navKey));
    document.title = `${title} · ${cfg.title}`;
    const key = parts.join("/");
    if (key !== lastKey) window.scrollTo(0, 0);
    lastKey = key;
  }

  // ---------- global interactions ----------
  document.addEventListener("click", (e) => {
    const seg = e.target.closest(".seg[data-ad]");
    if (seg) {
      e.preventDefault();
      const { parts } = route();
      if (parts[0] === "ad" && parts[1] === seg.dataset.ad && document.getElementById("vid")) seek(+seg.dataset.t);
      else location.hash = `#/ad/${seg.dataset.ad}?t=${seg.dataset.t}`;
      return;
    }
    const row = e.target.closest("tr[data-href]");
    if (row && !e.target.closest("a")) location.hash = row.dataset.href;
  });
  document.addEventListener("mouseover", (e) => {
    const el = e.target.closest && e.target.closest("[data-tip]");
    if (!el) { tip.style.display = "none"; return; }
    tip.innerHTML = el.dataset.tip;
    tip.style.display = "block";
  });
  document.addEventListener("mousemove", (e) => {
    if (tip.style.display !== "block") return;
    const pad = 14, r = tip.getBoundingClientRect();
    let x = e.clientX + pad, y = e.clientY + pad;
    if (x + r.width > innerWidth - 8) x = e.clientX - r.width - pad;
    if (y + r.height > innerHeight - 8) y = e.clientY - r.height - pad;
    tip.style.left = x + "px";
    tip.style.top = y + "px";
  });
  document.addEventListener("keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey || e.target.closest("input, textarea, video, select")) return;
    const { parts } = route();
    if (parts[0] !== "ad" || !AD[parts[1]]) return;
    const i = byRank.indexOf(AD[parts[1]]);
    const to = e.key === "ArrowLeft" ? byRank[i - 1] : e.key === "ArrowRight" ? byRank[i + 1] : null;
    if (to) location.hash = "#/ad/" + to.id;
  });
  window.addEventListener("hashchange", render);

  buildNav();
  render();
})();
