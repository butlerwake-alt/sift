/* Homepage Paper Bots Now — featured stock + crypto from NEW_EXPERIMENTS. Forward figures only. */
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
  function reported(v) {
    if (v == null || v === "" || (typeof v === "number" && !isFinite(v))) return "Not reported";
    return v;
  }
  function pct(v) {
    if (v == null || !isFinite(v)) return "Not reported";
    var sign = v > 0.00005 ? "+" : v < -0.00005 ? "−" : "";
    return sign + (Math.abs(v) * 100).toFixed(2) + "%";
  }
  function pts(v) {
    if (v == null || !isFinite(v)) return "Not reported";
    var sign = v > 0.00005 ? "+" : v < -0.00005 ? "−" : "";
    return sign + Math.abs(v).toFixed(2) + " pts";
  }
  function money(v) {
    if (v == null || !isFinite(v)) return "Not reported";
    return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function tone(v) {
    if (v == null || !isFinite(v)) return "flat";
    if (v > 0.0005) return "up";
    if (v < -0.0005) return "down";
    return "flat";
  }
  function statusClass(status) {
    var s = String(status || "");
    if (/halt/i.test(s)) return "status-halt";
    if (s === "Data stale") return "status-stale";
    if (s === "In cash") return "status-cash";
    if (s === "No signal") return "status-nosignal";
    if (s === "Awaiting first mark") return "status-await";
    return "status-live";
  }
  function familyOf(s) {
    if (window.SiftFactsheet && SiftFactsheet.familyOf) return SiftFactsheet.familyOf(s);
    if (s && s.family) return s.family;
    if (s && s.category === "Stock Strategy") return "Stock Strategy";
    return "Bot Strategy";
  }
  function isStock(s) { return familyOf(s) === "Stock Strategy"; }
  function isCrypto(s) {
    var fam = familyOf(s);
    return fam === "Bot Strategy" || /crypto/i.test(String(s.category || ""));
  }
  function markKey(s) {
    return String(s.last_data_update || s.as_of || s.forward_start || "");
  }
  function hasForwardRecord(s) {
    return s && (s.equity != null || s.return != null || (s.equity_curve && s.equity_curve.length));
  }
  function pickLatest(list) {
    return list.slice().sort(function (a, b) {
      var da = markKey(a);
      var db = markKey(b);
      if (da !== db) return db.localeCompare(da);
      return String(a.id || "").localeCompare(String(b.id || ""));
    })[0] || null;
  }
  function decisionText(s) {
    if (!s) return "Not reported";
    if (s.status) return s.status;
    if (s.last_signal) return String(s.last_signal);
    if (s.latest_decision) {
      var d = s.latest_decision;
      if (d.holding === "CASH" || (Array.isArray(d.holding) && d.holding.indexOf("CASH") >= 0 && d.holding.length === 1)) {
        return "In cash";
      }
      if (d.note) return d.note;
      try { return JSON.stringify(d); } catch (e) { return "Decision on record"; }
    }
    return "Not reported";
  }
  function exposureText(s) {
    if (!s || s.exposure == null || !isFinite(s.exposure)) return "Not reported";
    if (s.exposure < 0.005 || /cash/i.test(String(s.status || ""))) return "In cash";
    return (s.exposure * 100).toFixed(1) + "% exposed";
  }
  function benchName(s) {
    if (!s || !s.benchmark_key) return "Benchmark";
    return String(s.benchmark_key).replace(/^benchmark_/, "").replace(/_/g, " ").toUpperCase();
  }
  function stamp(value) {
    if (!value) return "Not reported";
    if (typeof window.prettyEtStamp === "function") return window.prettyEtStamp(value);
    return String(value);
  }
  function ddBits(s) {
    if (window.SiftFactsheet && SiftFactsheet.ddBadgeFromStrategy) {
      return SiftFactsheet.ddBadgeFromStrategy(s);
    }
    return "";
  }
  function histNote(s) {
    if (window.SiftFactsheet && SiftFactsheet.historicalDdWarning) {
      return SiftFactsheet.historicalDdWarning(s);
    }
    return "";
  }

  function card(s, kindLabel) {
    if (!s) {
      return '<article class="paper-bot-home-card is-empty"><p class="meta">No ' + esc(kindLabel) + " bot with a published forward record.</p></article>";
    }
    var href = "bots.html?id=" + encodeURIComponent(s.id);
    var ret = s.return;
    var gap = (ret != null && s.benchmark_return != null) ? (ret - s.benchmark_return) * 100 : null;
    var vBadge = (s.viral_claim_check || s.badge === "Viral-claim check")
      ? '<span class="viral-claim">Viral-claim check</span>'
      : (s.viral_prompt_check ? '<span class="viral-claim">Viral-prompt check</span>' : "");
    var expLabel = s.experiment_label
      ? '<span class="exp-label">New experiment</span>'
      : "";
    return '<article class="paper-bot-home-card">' +
      '<div class="bot-card-top"><span class="desk-label">' + esc(kindLabel) + "</span>" + expLabel + vBadge +
      '<span class="bot-status ' + statusClass(s.status) + '">' + esc(reported(s.status)) + "</span></div>" +
      "<h3><a href=\"" + href + "\">" + nameWithId(s) + "</a></h3>" +
      '<p class="bot-decision">Latest: <strong>' + esc(decisionText(s)) + "</strong></p>" +
      '<p class="bot-ret tone-' + tone(ret) + '">' + money(s.equity) +
      " <small>(" + pct(ret) + " forward)</small></p>" +
      ddBits(s) +
      histNote(s) +
      '<dl class="bot-facts">' +
      "<div><dt>Exposure</dt><dd>" + esc(exposureText(s)) + "</dd></div>" +
      "<div><dt>Last mark</dt><dd>" + esc(stamp(s.last_data_update || s.as_of)) + "</dd></div>" +
      "<div><dt>Days tracked</dt><dd>" + esc(reported(s.days_running != null ? String(s.days_running) : null)) + "</dd></div>" +
      "<div><dt>Forward max DD</dt><dd>" + pct(s.max_drawdown) + "</dd></div>" +
      "<div><dt>" + esc(benchName(s)) + " (matching)</dt><dd>" + pct(s.benchmark_return) + "</dd></div>" +
      "<div><dt>Vs bench</dt><dd class=\"tone-" + tone(gap == null ? null : gap / 100) + "\">" + pts(gap) + "</dd></div>" +
      "</dl>" +
      (s.days_running != null && s.days_running < 90
        ? '<p class="meta early-flag">Too early to tell</p>'
        : "") +
      '<p class="meta"><a href="' + href + '">Open factsheet →</a></p>' +
      "</article>";
  }

  function ddState(opts) {
    if (window.SiftFactsheet && SiftFactsheet.drawdownState) return SiftFactsheet.drawdownState(opts);
    var f = opts.forwardMaxDd, h = opts.backtestMaxDd;
    return {
      forwardBreach: f != null && f < -0.10,
      historicalBreach: h != null && h < -0.10,
      halted: /\bhalt/i.test(String(opts.status || "")) || opts.halted === true
    };
  }

  function curveDd(points) {
    var peak = null, worst = 0;
    (points || []).forEach(function (p) {
      var v = Number(p.equity);
      if (!isFinite(v)) return;
      if (peak == null || v > peak) peak = v;
      worst = Math.min(worst, v / peak - 1);
    });
    return points && points.length >= 2 ? worst : null;
  }

  function deskGroup() {
    var sift = (typeof SIFT !== "undefined" && SIFT) || window.SIFT || null;
    var hist = window.SIFT_DESK_HIST_DD || null;
    var group = { title: "Desk strategies", rows: [], histKnown: 0, histPending: !hist };
    ((sift && sift.strategies) || []).forEach(function (s) {
      var fwd = curveDd(s.points);
      if (fwd == null) return;
      var h = hist && hist[s.n] != null ? hist[s.n] : null;
      if (h != null) group.histKnown += 1;
      group.rows.push({
        name: displayName(s),
        fwd: fwd,
        state: ddState({ forwardMaxDd: fwd, backtestMaxDd: h, status: s.status, halted: s.halted })
      });
    });
    var starts = ((sift && sift.strategies) || []).map(function (s) { return s.start; }).filter(Boolean).sort();
    group.since = starts.length ? starts[0] : null;
    return group;
  }

  function botGroup(strategies) {
    var group = { title: "Paper bots", rows: [], histKnown: 0, histPending: false };
    var starts = [];
    strategies.forEach(function (s) {
      if (!s || s.available === false || s.excluded_from_rankings || s.max_drawdown == null) return;
      var h = s.backtest && s.backtest.max_drawdown != null ? s.backtest.max_drawdown : null;
      if (h != null) group.histKnown += 1;
      if (s.forward_start) starts.push(s.forward_start);
      group.rows.push({
        name: displayName(s),
        fwd: s.max_drawdown,
        state: ddState({ forwardMaxDd: s.max_drawdown, backtestMaxDd: h, backtest: s.backtest, status: s.status, halted: s.halted })
      });
    });
    starts.sort();
    group.since = starts.length ? starts[0] : null;
    return group;
  }

  function groupHtml(g, cashBeat) {
    var fwd = g.rows.filter(function (r) { return r.state.forwardBreach && !r.state.halted; });
    var halted = g.rows.filter(function (r) { return r.state.halted; });
    var hist = g.rows.filter(function (r) { return r.state.historicalBreach; });
    var out = '<section class="risk-group"><h4>' + esc(g.title) + ' <span class="meta">' + g.rows.length +
      " with forward marks" + (g.since ? " · from " + esc(shortDay(g.since)) : "") + "</span></h4><ul>";
    if (fwd.length) {
      out += '<li><strong>' + fwd.length + '</strong> <span class="dd-breach dd-fwd">Forward breach · still tracking</span>' +
        '<small>' + fwd.map(function (r) { return esc(r.name) + " " + pct(r.fwd); }).join(" · ") + "</small></li>";
    } else {
      out += '<li class="risk-none">No forward breach: every book in this group is within −10%.</li>';
    }
    if (halted.length) {
      out += '<li><strong>' + halted.length + '</strong> <span class="dd-breach dd-halt">Halted</span><small>' +
        halted.map(function (r) { return esc(r.name); }).join(" · ") + "</small></li>";
    }
    if (g.histPending) {
      out += '<li class="risk-none">Loading historical backtest drawdowns…</li>';
    } else if (hist.length) {
      out += '<li><strong>' + hist.length + '</strong> <span class="dd-breach dd-hist">Historical backtest breach</span>' +
        '<small>of ' + g.histKnown + " with a backtest drawdown on file</small></li>";
    } else {
      out += '<li class="risk-none">No historical backtest breach among the ' + g.histKnown + " with a backtest on file.</li>";
    }
    if (cashBeat) out += '<li><strong>' + cashBeat + '</strong> in cash while ahead of a falling benchmark</li>';
    out += "</ul></section>";
    return out;
  }

  function shortDay(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
    if (!m) return iso || "";
    var names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    return names[parseInt(m[2], 10) - 1] + " " + parseInt(m[3], 10);
  }

  function riskSummary(strategies) {
    var desk = deskGroup();
    var bots = botGroup(strategies);
    var anyHalt = desk.rows.concat(bots.rows).some(function (r) { return r.state.halted; });
    var cashBeat = 0;
    strategies.forEach(function (s) {
      if ((s.exposure == null || s.exposure < 0.005) && s.return != null && s.benchmark_return != null && s.return > s.benchmark_return && s.benchmark_return < 0) cashBeat += 1;
    });
    return '<aside class="home-risk" aria-labelledby="home-risk-title">' +
      '<p class="desk-label">Risk · 10% drawdown desk limit</p>' +
      '<h3 id="home-risk-title">Paper risk snapshot</h3>' +
      groupHtml(desk, 0) + groupHtml(bots, cashBeat) +
      '<p class="meta">Two separate groups, counted separately. The leaderboard below mixes both, so its counts only match a group here when the group matches. ' +
      (anyHalt ? "" : "No book has a recorded halt, so nothing is labeled Halted. ") +
      'A bot at 0.00% forward drawdown can still carry a historical backtest breach. <a href="methodology.html#dd-limit">How the 10% limit works</a></p>' +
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

  function render() {
    var host = document.getElementById("paper-bots-mount");
    var stampEl = document.getElementById("paper-bots-stamp");
    var riskHost = document.getElementById("home-risk-mount");
    if (!host) return;
    var board = window.NEW_EXPERIMENTS;
    if (!board || !board.strategies) {
      host.innerHTML = "<p class=\"meta\">Paper bot data file is missing.</p>";
      return;
    }
    if (stampEl) {
      var when = stamp(board.generated_at);
      stampEl.textContent = "Forward paper only · " + (board.experiment_label || "New experiment") +
        " · board built " + when;
    }
    var all = board.strategies.filter(hasForwardRecord);
    var stock = pickLatest(all.filter(isStock));
    var crypto = pickLatest(all.filter(isCrypto));
    host.innerHTML = card(stock, "Stock / ETF") + card(crypto, "Crypto");
    if (riskHost) riskHost.innerHTML = riskSummary(board.strategies);
    updatesPreview();
    if (!riskBound) {
      riskBound = true;
      document.addEventListener("sift:hist-dd", function () {
        var h = document.getElementById("home-risk-mount");
        if (h && window.NEW_EXPERIMENTS) h.innerHTML = riskSummary(window.NEW_EXPERIMENTS.strategies || []);
      });
    }
  }
  var riskBound = false;

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", render);
  else render();
})();
