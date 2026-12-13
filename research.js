/* Renders research.html from RESEARCH (research_data.js). Supports multiple frozen experiments. Historical backtests only. */
function rPct(v, d = 1) {
  if (v == null || !Number.isFinite(v)) return "—";
  const s = v > 0 ? "+" : v < 0 ? "−" : "";
  return s + Math.abs(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }) + "%";
}
function rNum(v, d = 2) { return v == null || !Number.isFinite(v) ? "—" : (v < 0 ? "−" : "") + Math.abs(v).toFixed(d); }
function esc(t) { return String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function displayName(s) { return (s && (s.display_name || s.name)) || ""; }
function nameWithId(s) {
  const id = s && (s.key || s.id);
  return esc(displayName(s)) + (id ? ' <span class="strat-id">' + esc(id) + "</span>" : "");
}
const VERDICT_TONE = { Promising: "up", Mixed: "flat", Failed: "down" };

function experimentList(R) {
  if (Array.isArray(R.experiments) && R.experiments.length) return R.experiments;
  return [{
    id: "legacy",
    date: "",
    label: R.label || "Historical backtests",
    folder: "",
    method: R.method || [],
    dataManifest: R.dataManifest || {},
    strategies: R.strategies || [],
  }];
}

function detailParams() {
  const params = new URLSearchParams(location.search);
  return {
    exp: params.get("exp") || params.get("id") || "",
    key: params.get("key") || params.get("s") || "",
  };
}

function renderResearchFactsheet(exp, s) {
  const host = document.getElementById("rexperiments");
  const nav = document.getElementById("rruns");
  const sky = document.querySelector(".page-sky");
  const chrome = document.getElementById("research-index-chrome");
  if (nav) nav.hidden = true;
  if (sky) sky.hidden = true;
  if (chrome) chrome.hidden = true;
  const FS = window.SiftFactsheet;
  host.innerHTML = `<p><a class="back" href="research.html">← All researched strategies</a></p><div id="factsheet-mount"></div>`;
  document.title = displayName(s) + " · Research · SIFT";
  if (!FS) {
    document.getElementById("factsheet-mount").textContent = "Factsheet module failed to load.";
    return;
  }
  FS.render(document.getElementById("factsheet-mount"), FS.fromResearch(s, exp));
}

function renderExperiment(exp, host) {
  const section = document.createElement("section");
  section.className = "research-run";
  section.id = exp.id;
  const dateLabel = exp.date ? `Run date ${esc(exp.date)}` : "Frozen run";
  const counts = { Promising: 0, Mixed: 0, Failed: 0 }; let pass = 0;
  exp.strategies.forEach((s) => { counts[s.verdict]++; if (s.ddLimit === "PASS") pass++; });
  const folder = exp.folder || "";
  const man = exp.dataManifest || {};
  const retrieved = (man.retrieved_et || man.retrieved_utc || "").toString().trim();

  section.innerHTML = `
    <header class="run-head">
      <p class="eyebrow">${esc(exp.label)}</p>
      <h2>${dateLabel}</h2>
      <p class="meta">Frozen folder <code>${esc(folder || exp.id)}</code>. Results files in that run were not recalculated for this page.</p>
    </header>
    <div class="tally">${[["up", counts.Promising, "Promising"], ["flat", counts.Mixed, "Mixed"], ["down", counts.Failed, "Failed"], [pass ? "up" : "down", pass + " of " + exp.strategies.length, "Pass 10% drawdown limit"]]
      .map(([t, c, l]) => `<article class="tone-${t}"><strong>${c}</strong><span>${l}</span></article>`).join("")}</div>
    <section class="ladder" data-fold-title="Ranked results · ${esc(exp.date || exp.id)}" data-fold-sum="History, not live signals." data-fold-group="research" data-fold-id="${esc(exp.id)}-table">
      <h2>Ranked by the pre-written verdict rule, then Sharpe versus buy-and-hold</h2>
      <div class="rtable"><table>
        <thead><tr><th>Strategy</th><th>Market</th><th>Return</th><th>Max DD</th><th>Hold return</th><th>Hold DD</th><th>Recent</th><th>Hold recent</th><th>Verdict</th><th>10% limit</th></tr></thead>
        <tbody>
        ${exp.strategies.map((s) => `<tr><th><a href="research.html?exp=${encodeURIComponent(exp.id)}&key=${encodeURIComponent(s.key)}">${nameWithId(s)}</a></th><td>${esc(s.market)}</td><td>${rPct(s.full.strat.total_return_pct, 0)}</td><td>${rPct(s.full.strat.max_dd_pct)}</td><td>${rPct(s.full.hold.total_return_pct, 0)}</td><td>${rPct(s.full.hold.max_dd_pct)}</td><td>${rPct(s.recent.strat.total_return_pct)}</td><td>${rPct(s.recent.hold.total_return_pct)}</td><td class="tone-${VERDICT_TONE[s.verdict]}">${s.verdict}</td><td class="${s.ddLimit === "PASS" ? "tone-up" : "tone-down"}">${s.ddLimit}</td></tr>`).join("")}
        </tbody>
      </table></div>
    </section>
    <details class="tv-more rmethod"><summary>How this run was tested · ${esc(exp.date || exp.id)}</summary><div class="body" style="padding:.5rem .75rem">
      <ul class="rules">${(exp.method || []).map((m) => `<li>${esc(m)}</li>`).join("")}</ul>
      <p class="meta">Data snapshot retrieved ${esc(retrieved)} ET. Code and results: <a href="${esc(folder)}/backtest.py">backtest.py</a> · <a href="${esc(folder)}/results.json">results.json</a> · <a href="${esc(folder)}/manifest.json">data hashes</a>.</p>
    </div></details>
    <div class="rgrid" data-fold-title="Strategies · ${esc(exp.date || exp.id)}" data-fold-sum="Open a row for the factsheet." data-fold-group="research" data-fold-id="${esc(exp.id)}-cards"></div>
  `;
  host.append(section);
  const cards = section.querySelector(".rgrid");
  exp.strategies.forEach((s, i) => {
    const tone = VERDICT_TONE[s.verdict];
    const el = document.createElement("details");
    el.className = "rcard card tv-rcard tone-" + tone;
    el.id = `${exp.id}-${s.key}`;
    el.innerHTML = `
      <summary class="rc-sum"><span class="row-name">${nameWithId(s)}</span><span class="row-pnl">${rPct(s.full.strat.total_return_pct, 0)} · ${esc(s.verdict)}</span><span class="fold-chevron" aria-hidden="true"></span></summary>
      <div class="drawer-body" style="display:block;padding-top:0.4rem">
      <div class="card-top"><span class="num">R${String(i + 1).padStart(2, "0")} · ${esc(s.family || s.category)}</span><span class="tag">${esc(exp.date || exp.id)} · ${esc(s.market)}</span></div>
      <p class="plain">${esc(s.plain)}</p>
      <p class="meta"><a href="research.html?exp=${encodeURIComponent(exp.id)}&key=${encodeURIComponent(s.key)}">Open factsheet →</a></p>
      </div>`;
    cards.append(el);
  });
}

function renderResearch() {
  const R = RESEARCH;
  const experiments = experimentList(R);
  const detail = detailParams();
  if (detail.key) {
    let found = null;
    let foundExp = null;
    experiments.forEach((exp) => {
      if (detail.exp && exp.id !== detail.exp) return;
      const hit = exp.strategies.find((s) => s.key === detail.key);
      if (hit) { found = hit; foundExp = exp; }
    });
    if (!found) {
      experiments.forEach((exp) => {
        const hit = exp.strategies.find((s) => s.key === detail.key);
        if (hit && !found) { found = hit; foundExp = exp; }
      });
    }
    if (found) {
      document.getElementById("rlabel").textContent = foundExp.label;
      renderResearchFactsheet(foundExp, found);
      return;
    }
  }

  document.getElementById("rlabel").textContent = R.label;
  const chrome = document.getElementById("research-index-chrome");
  const sky = document.querySelector(".page-sky");
  if (chrome) chrome.hidden = false;
  if (sky) sky.hidden = false;
  const dates = experiments.map((e) => e.date).filter(Boolean);
  const preview = document.getElementById("rpreview");
  if (preview) {
    preview.innerHTML = [
      "<span>Historical backtest</span>",
      ...dates.map((d) => `<span>Run ${esc(d)}</span>`),
      "<span>Not financial advice</span>",
    ].join("");
  }
  const nav = document.getElementById("rruns");
  if (nav) {
    nav.hidden = false;
    nav.innerHTML = `<p class="meta">Experiments on this page:</p><ul class="rules">${experiments.map((e) =>
      `<li><a href="#${esc(e.id)}">${esc(e.label)}</a> — run date <b>${esc(e.date || "—")}</b>, folder <code>${esc(e.folder || e.id)}</code></li>`
    ).join("")}</ul>`;
  }
  const key = document.getElementById("research-key");
  if (key) {
    const items = experiments.map((exp) => {
      const c = { Promising: 0, Mixed: 0, Failed: 0 }; let pass = 0;
      exp.strategies.forEach((s) => { c[s.verdict] = (c[s.verdict] || 0) + 1; if (s.ddLimit === "PASS") pass++; });
      return "<li><b>" + esc(exp.date || exp.id) + "</b>: " + exp.strategies.length + " strategies tested · " + c.Promising + " Promising, " + c.Mixed + " Mixed, " + c.Failed + " Failed · " + pass + " pass the 10% drawdown limit.</li>";
    });
    items.push("<li>These are frozen historical backtests, not live signals. Results files were not recalculated for this page.</li>");
    items.push("<li>Tap a strategy row for its plain-English summary, or open the factsheet for the full evidence.</li>");
    key.innerHTML = "<h2>Key takeaways</h2><ul>" + items.join("") + "</ul>";
  }
  const host = document.getElementById("rexperiments");
  host.innerHTML = "";
  experiments.forEach((exp) => renderExperiment(exp, host));
}
