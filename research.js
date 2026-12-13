/* Renders research.html from RESEARCH (research_data.js). Supports multiple frozen experiments. Historical backtests only. */
function rPct(v, d = 1) {
  if (v == null || !Number.isFinite(v)) return "—";
  const s = v > 0 ? "+" : v < 0 ? "−" : "";
  return s + Math.abs(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }) + "%";
}
function rNum(v, d = 2) { return v == null || !Number.isFinite(v) ? "—" : (v < 0 ? "−" : "") + Math.abs(v).toFixed(d); }
function esc(t) { return String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function displayName(s) { return (s && (s.display_name || s.name)) || ""; }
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
  document.getElementById("research-index-chrome").hidden = true;
  const FS = window.SiftFactsheet;
  host.innerHTML = `<p><a class="back" href="research.html#${encodeURIComponent(exp.id)}">← Backtests</a></p><div id="factsheet-mount"></div>`;
  document.title = displayName(s) + " · Research · SIFT";
  if (!FS) {
    document.getElementById("factsheet-mount").textContent = "Factsheet module failed to load.";
    return;
  }
  FS.render(document.getElementById("factsheet-mount"), FS.fromResearch(s, exp));
}

function resultMetric(label, value, comparison = "") {
  return `<div class="backtests-metric"><dt>${label}</dt><dd>${value}</dd>${comparison ? `<dd class="backtests-comparison">${comparison}</dd>` : ""}</div>`;
}

function strategyRow(exp, s) {
  const { full, recent } = s;
  const href = `research.html?exp=${encodeURIComponent(exp.id)}&key=${encodeURIComponent(s.key)}`;
  return `
    <li id="${esc(exp.id)}-${esc(s.key)}" class="backtests-item">
      <a class="backtests-row" href="${href}">
        <div class="backtests-name"><strong>${esc(displayName(s))}</strong><span>${esc(s.market)}</span></div>
        <dl class="backtests-metrics">
          ${resultMetric("Full return", rPct(full.strat.total_return_pct), rPct(full.hold.total_return_pct) + " hold")}
          ${resultMetric("Recent return", rPct(recent.strat.total_return_pct), rPct(recent.hold.total_return_pct) + " hold")}
          ${resultMetric("Max drawdown", rPct(full.strat.max_dd_pct), rPct(full.hold.max_dd_pct) + " hold")}
        </dl>
        <div class="backtests-status">
          <strong class="backtests-${VERDICT_TONE[s.verdict] || "flat"}">${esc(s.verdict)}</strong>
          <span>10% limit · ${esc(s.ddLimit)}</span>
        </div>
        <span class="backtests-arrow" aria-hidden="true">›</span>
      </a>
    </li>`;
}

function renderExperiment(exp, host) {
  const section = document.createElement("section");
  section.className = "backtests-run";
  section.id = exp.id;
  const counts = { Promising: 0, Mixed: 0, Failed: 0 };
  let pass = 0;
  exp.strategies.forEach((s) => {
    counts[s.verdict]++;
    if (s.ddLimit === "PASS") pass++;
  });
  const folder = exp.folder || "";
  const man = exp.dataManifest || {};
  const retrieved = (man.retrieved_et || man.retrieved_utc || "").toString().trim();

  section.innerHTML = `
    <header class="backtests-run-head">
      <h2>${esc(exp.date || exp.label)}</h2>
      <p>${counts.Promising} promising · ${counts.Mixed} mixed · ${counts.Failed} failed · ${pass} of ${exp.strategies.length} within 10% drawdown</p>
    </header>
    <ol class="backtests-results" aria-label="Strategies ranked by verdict and Sharpe versus buy-and-hold">
      ${exp.strategies.map((s) => strategyRow(exp, s)).join("")}
    </ol>
    <details class="backtests-method">
      <summary>How this run was tested</summary>
      <div class="backtests-method-body">
        <p>Ranked by the run’s verdict rule, then Sharpe versus buy-and-hold.</p>
        <ul>${(exp.method || []).map((m) => `<li>${esc(m)}</li>`).join("")}</ul>
        ${retrieved ? `<p>Data snapshot retrieved ${esc(retrieved)}.</p>` : ""}
        ${folder ? `<p><a href="${esc(folder)}/backtest.py">Backtest code</a> · <a href="${esc(folder)}/results.json">Results JSON</a> · <a href="${esc(folder)}/manifest.json">Data hashes</a></p>` : ""}
      </div>
    </details>
  `;
  host.append(section);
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
      renderResearchFactsheet(foundExp, found);
      return;
    }
  }

  document.getElementById("rruns").innerHTML = experiments.map((exp) =>
    `<a href="#${esc(exp.id)}">${esc(exp.date || exp.label)}</a>`
  ).join("");
  const host = document.getElementById("rexperiments");
  host.innerHTML = "";
  experiments.forEach((exp) => renderExperiment(exp, host));
}
