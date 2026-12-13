/* terminal.js: shared formatters, sparkline and the one collapsible strategy row used by the
   terminal-style pages. Reads rows that scoreboard.js already computes; changes no numbers.
   Paper trading only. */
(function () {
  "use strict";
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function money(n) { return n == null || !isFinite(n) ? "—" : "$" + Number(n).toLocaleString("en-US", { maximumFractionDigits: 0 }); }
  function pct(v, d) { if (v == null || !isFinite(v)) return "—"; var x = v * 100; return (x > 0.005 ? "+" : x < -0.005 ? "−" : "") + Math.abs(x).toFixed(d == null ? 2 : d) + "%"; }
  function tone(v) { return v == null || !isFinite(v) ? "fl" : v > 0.00005 ? "up" : v < -0.00005 ? "dn" : "fl"; }
  function spark(vals, w, h, color) {
    vals = (vals || []).filter(function (v) { return typeof v === "number" && isFinite(v); });
    if (vals.length < 2) return "";
    var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals), r = mx - mn || 1;
    var pts = vals.map(function (v, i) { return (i / (vals.length - 1) * (w - 2) + 1).toFixed(1) + "," + (h - 2 - (v - mn) / r * (h - 4) + 1).toFixed(1); }).join(" ");
    return '<svg width="' + w + '" height="' + h + '" viewBox="0 0 ' + w + " " + h + '" aria-hidden="true"><polyline fill="none" stroke="' + (color || "#3a4a5c") + '" stroke-width="1.4" stroke-linejoin="round" points="' + pts + '"/></svg>';
  }
  function curveVals(c) { return (c || []).map(function (p) { return typeof p === "number" ? p : (p && (p.equity != null ? p.equity : p.value != null ? p.value : Array.isArray(p) ? p[1] : null)); }); }
  function whyOf(s) { if (!s) return ""; var w = s.why; return typeof w === "string" ? w : (w && w.text) || ""; }
  function strip(h) { return String(h || "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim(); }

  // Adds presentation fields to scoreboard rows. Label rule matches the scoreboard's own
  // drawdown flag: over the 10% limit (forward or historical) = Research-only, else Eligible.
  function decorate(rows) {
    return (rows || []).map(function (r) {
      var s = r.src || null;
      var curve = s ? (s.points ? curveVals(s.points) : curveVals(s.equity_curve)) : [];
      return Object.assign({}, r, {
        label: r.overDd ? "research-only" : "eligible",
        why: s ? whyOf(s) : (r.extra || ""),
        curve: curve,
        ddText: strip(r.ddBadge),
        viral: !!(s && (s.viral_claim_check || s.viral_prompt_check)),
        newExp: !!(s && s.experiment_label),
        early: r.days != null && r.days < 90,
        cleanName: strip(r.name)
      });
    });
  }
  // Identical to the scoreboard's default order: forward Sharpe, high to low; rows without
  // a Sharpe go last, ordered by return.
  function sortSharpe(a, b) { var as = a.sharpe, bs = b.sharpe; if (as == null && bs == null) return (b.ret || -999) - (a.ret || -999); if (as == null) return 1; if (bs == null) return -1; return bs - as; }

  function dd(v) { return v == null || !isFinite(v) ? "—" : (v * 100).toFixed(1).replace("-", "−") + "%"; }
  function row(r, i) {
    var badge = r.label === "eligible" ? '<span class="tv-b ok" title="Drawdown inside the 10% limit">Eligible</span>' : '<span class="tv-b warn" title="Has broken the 10% drawdown limit (forward or historical)">Research-only</span>';
    var gap = r.gapPts == null ? "" : (r.gapPts > 0 ? "+" : "−") + Math.abs(r.gapPts).toFixed(1) + " pts";
    var fwdBreach = r.maxDd != null && r.maxDd < -0.10;
    var where = r.label === "research-only" ? (fwdBreach ? "forward paper record" : "backtest record") : "";
    var cat = r.category || r.family || "";
    var sub = esc(cat) + " · " + (r.days == null ? "—" : r.days + "d") + " · DD " + dd(r.maxDd) + (!fwdBreach && r.label === "research-only" && r.histDd != null ? " (backtest " + dd(r.histDd) + ")" : "");
    var color = r.ret > 0.00005 ? "#067647" : r.ret < -0.00005 ? "#c0162c" : "#5a6b7d";
    var chips = (r.newExp ? '<span class="tv-b info">New experiment</span> ' : "") + (r.viral ? '<span class="tv-b">Viral-claim check</span> ' : "");
    var det = '<div class="tv-det"><h4>Why we picked this</h4><p>' + esc(r.why || "Note not recorded for this row.") + "</p>" +
      "<h4>Category and label</h4><p>" + esc(r.family && r.category && r.family !== r.category ? r.category + " · " + r.family : cat || "—") + " · " +
      (r.label === "eligible" ? "Eligible: drawdown inside the 10% limit." : "Research-only: broke the 10% drawdown limit in its " + where + ", still tracked for learning.") +
      (r.ddText ? " (" + esc(r.ddText) + ")" : "") + "</p>" + (chips ? '<p style="margin-top:.3rem">' + chips + "</p>" : "") +
      '<dl class="tv-kv"><div><dt>Return</dt><dd class="' + tone(r.ret) + '">' + pct(r.ret) + "</dd></div><div><dt>Benchmark</dt><dd>" + pct(r.benchRet) + (gap ? " (" + gap + ")" : "") + "</dd></div><div><dt>Max DD</dt><dd>" + dd(r.maxDd) + "</dd></div><div><dt>Days</dt><dd>" + (r.days == null ? "—" : r.days) + "</dd></div><div><dt>Sharpe</dt><dd>" + (r.sharpe == null ? "—" : r.sharpe.toFixed(2)) + "</dd></div><div><dt>Value</dt><dd>" + money(r.equity) + "</dd></div></dl>" +
      (r.early ? '<p style="margin-top:.4rem;color:#8a5a00;font-size:.72rem">Under 90 days of forward data: too early to judge.</p>' : "") +
      '<a class="more" href="' + esc(r.href) + '">Full factsheet →</a></div>';
    return '<details class="tv-row" data-label="' + r.label + '"><summary>' +
      '<span class="rk">' + (i + 1) + '</span><span class="nm">' + esc(r.cleanName) + " " + badge + "</span>" +
      '<span class="cx l cat">' + esc(cat) + '</span><span class="cx dy">' + (r.days == null ? "—" : r.days) + "</span>" +
      '<span class="sub">' + sub + "</span>" +
      '<span class="rt ' + tone(r.ret) + '">' + pct(r.ret) + "</span>" +
      '<span class="cx vb ' + tone(r.benchRet) + '">' + pct(r.benchRet) + '</span><span class="cx dd">' + dd(r.maxDd) + '</span><span class="cx sh">' + (r.sharpe == null ? "—" : r.sharpe.toFixed(2)) + "</span>" +
      '<span class="sp">' + spark(r.curve, 64, 22, color) + "</span></summary>" + det + "</details>";
  }

  // strategy.html: short takeaway box for one desk strategy, from the scoreboard's own row.
  function strategyKey() {
    var host = document.getElementById("st-key");
    if (!host || !window.SiftScore) return;
    var n = new URLSearchParams(location.search).get("n");
    var rows = decorate(SiftScore.collect(typeof SIFT !== "undefined" ? SIFT : null, window.NEW_EXPERIMENTS, { noMeme: true }));
    var r = rows.filter(function (x) { return x.id === "desk-" + n; })[0];
    if (!r) { host.hidden = true; return; }
    var ranked = rows.filter(function (x) { return x.ret != null; }).sort(sortSharpe);
    var pos = ranked.indexOf(r) + 1;
    var badge = r.label === "eligible" ? '<span class="tv-b ok">Eligible</span>' : '<span class="tv-b warn">Research-only</span>';
    host.innerHTML = "<h2>Key takeaways</h2><ul>" +
      "<li><b>" + esc(r.cleanName) + "</b> " + badge + " · " + esc(r.category || "") + (r.family ? " · " + esc(r.family) : "") + "</li>" +
      "<li>Forward return <b class=\"" + tone(r.ret) + "\">" + pct(r.ret) + "</b> in " + (r.days == null ? "—" : r.days) + " days vs benchmark " + pct(r.benchRet) + ". Max drawdown " + dd(r.maxDd) + (r.ddText ? " (" + esc(r.ddText) + ")" : "") + ".</li>" +
      "<li>" + (pos ? "#" + pos + " of " + ranked.length + " on the scoreboard by forward Sharpe" + (r.sharpe != null ? " (" + r.sharpe.toFixed(2) + ")" : "") + ". " : "") + (r.early ? "Under 90 days of forward data: too early to judge." : "") + "</li></ul>";
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", strategyKey); else strategyKey();
  window.TV = { esc: esc, money: money, pct: pct, tone: tone, spark: spark, dd: dd, decorate: decorate, sortSharpe: sortSharpe, row: row };
})();
