/* Homepage risk snapshot and recent-updates strip. The Paper Strategy Lab itself lives in lab.js / lab-ui.js. */
(function () {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function displayName(s) { return (s && (s.display_name || s.name)) || ""; }
  function nameWithId(s) {
    var id = s && s.id;
    return esc(displayName(s)) + (id ? ' <span class="strat-id">' + esc(id) + "</span>" : "");
  }
  /* Counts every running strategy the lab knows about (desk, new bots and copy bots), from the same model the lab cards use. */
  function riskSummary(list) {
    var running = list.filter(function (s) { return !s.planned && !s.notStarted; });
    var fwd = 0, hist = 0, halt = 0, cashBeat = 0;
    running.forEach(function (s) {
      if (s.breach.halted) halt += 1;
      else if (s.breach.forward) fwd += 1;
      if (s.breach.historical && !s.breach.forward && !s.breach.halted) hist += 1;
      if (s.position && s.position.kind === "cash" && isFinite(s.ret) && isFinite(s.benchRet) && s.ret > s.benchRet && s.benchRet < 0) cashBeat += 1;
    });
    return '<aside class="home-risk" aria-labelledby="home-risk-title">' +
      '<p class="desk-label">Risk · 10% drawdown desk limit</p>' +
      '<h3 id="home-risk-title">Paper risk snapshot</h3>' +
      "<ul>" +
      "<li><strong>" + fwd + "</strong> of " + running.length + " running strategies have a recorded forward breach · still tracking</li>" +
      "<li><strong>" + halt + "</strong> halted · in cash (recorded status)</li>" +
      "<li><strong>" + hist + "</strong> historical breach only (backtest, where recorded)</li>" +
      (cashBeat ? "<li><strong>" + cashBeat + "</strong> in cash while ahead of a falling benchmark</li>" : "") +
      "</ul>" +
      '<p class="meta">A strategy at 0.00% forward drawdown can still carry a historical breach. Halt only when status records it. <a href="methodology.html#dd-limit">How the 10% limit works</a></p>' +
      "</aside>";
  }

  function updatesPreview() {
    var host = document.getElementById("home-updates-mount");
    if (!host) return;
    var sift = (typeof SIFT !== "undefined" && SIFT) || window.SIFT || null;
    var entries = (sift && sift.updates) || [];
    if (!entries.length) {
      host.innerHTML = '<p class="meta">No updates log entries yet.</p>';
      return;
    }
    var items = entries.slice(0, 3).map(function (e) {
      var tip = (e.items && e.items[0]) ? e.items[0] : "";
      return '<li><a href="updates.html"><time datetime="' + esc(e.date || "") + '">' +
        esc(e.title || e.date || "Update") + "</time></a>" +
        (tip ? '<span class="meta">' + esc(tip) + "</span>" : "") + "</li>";
    }).join("");
    host.innerHTML = '<p class="desk-label">Latest changes</p><h3>Recent updates</h3><ul class="home-updates-list">' +
      items + '</ul><p class="meta"><a href="updates.html">All updates →</a></p>';
  }

  function render(list) {
    var riskHost = document.getElementById("home-risk-mount");
    if (riskHost && list && list.length) riskHost.innerHTML = riskSummary(list);
    updatesPreview();
  }

  window.renderPaperBotsHome = render;
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { render(null); });
  else render(null);
})();
