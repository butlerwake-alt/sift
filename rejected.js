/* SIFT Rejected Strategies: tap-to-open terminal rows from data/rejected.json. Presentation only. */
(function () {
  "use strict";
  var RED = /drawdown|negative after costs/i;
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  function render(data) {
    var ideas = Array.isArray(data.ideas) ? data.ideas : [];
    var count = document.getElementById("rj-count");
    if (count && ideas.length) count.innerHTML = "<b>" + ideas.length + "</b> " + esc(data.count_label || "rejected");
    var sub = document.getElementById("rj-sub");
    if (sub && data.subtitle) sub.textContent = data.subtitle;
    var tally = {};
    ideas.forEach(function (idea) { (idea.tags || []).forEach(function (t) { tally[t] = (tally[t] || 0) + 1; }); });
    var key = document.getElementById("rj-key");
    if (key && ideas.length) {
      var parts = Object.keys(tally).sort(function (a, b) { return tally[b] - tally[a]; }).map(function (t) { return "<b>" + tally[t] + "</b> " + esc(t.toLowerCase()); });
      key.innerHTML = "<h2>Key takeaways</h2><ul><li><b>" + ideas.length + " ideas</b> were tested and ruled out. None moved to forward paper testing.</li>" +
        (parts.length ? "<li>Reasons: " + parts.join(" · ") + ". An idea can fail more than one rule.</li>" : "") +
        "<li>Failed ideas stay public so the wins on the scoreboard are not cherry-picked.</li></ul>";
    }
    var list = document.getElementById("rj-list");
    if (!list) return;
    list.innerHTML = ideas.map(function (idea, i) {
      var tags = (idea.tags || []).map(function (t) { return '<span class="tv-b' + (RED.test(t) ? " bad" : "") + '">' + esc(t) + "</span>"; }).join("");
      return '<details class="tv-row rj" role="listitem"><summary><span class="rk" aria-hidden="true">✕</span><span class="nm">' + esc(idea.name) + "</span>" +
        '<span class="sub">' + tags + "</span></summary>" +
        '<div class="tv-det"><h4>Why it was rejected</h4><p class="rj-why">' + esc(idea.why) + "</p></div></details>";
    }).join("");
    window.__rjReady = true;
  }

  fetch("data/rejected.json", { cache: "no-store" })
    .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
    .then(render)
    .catch(function (e) {
      var list = document.getElementById("rj-list");
      if (list) list.innerHTML = '<p class="tv-note">The Rejected Strategies list could not load.</p>';
      window.__rjError = String(e);
    });
})();
