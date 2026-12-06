/* Bitcoin conditions board: renders data/btc_conditions.json. Educational context only. */
(function () {
  "use strict";

  var DATA_URL = "data/btc_conditions.json";
  var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function num(v) {
    return typeof v === "number" && isFinite(v) ? v : null;
  }

  function money(v) {
    return "$" + Math.round(v).toLocaleString("en-US");
  }

  function pctColor(p) {
    var x = Math.max(0, Math.min(100, p)) / 100;
    var stops = [[0, [61, 206, 134]], [0.45, [230, 179, 37]], [0.7, [255, 138, 74]], [1, [255, 107, 122]]];
    for (var i = 0; i < stops.length - 1; i++) {
      var a = stops[i][0], b = stops[i + 1][0];
      if (x <= b || i === stops.length - 2) {
        var t = Math.max(0, Math.min(1, (x - a) / (b - a)));
        var ca = stops[i][1], cb = stops[i + 1][1];
        var c = [0, 1, 2].map(function (k) { return Math.round(ca[k] + (cb[k] - ca[k]) * t); });
        return "rgb(" + c.join(",") + ")";
      }
    }
    return "#ff6b7a";
  }

  function bandClass(band) {
    var b = String(band || "").toLowerCase();
    return { extreme: "band-extreme", high: "band-high", elevated: "band-elevated", calm: "band-calm" }[b] || "band-elevated";
  }

  function dirClass(label) {
    var b = String(label || "").toLowerCase();
    return { bullish: "dir-bullish", bearish: "dir-bearish", neutral: "dir-neutral" }[b] || "dir-neutral";
  }

  function polar(cx, cy, r, deg) {
    var a = deg * Math.PI / 180;
    return [cx + r * Math.cos(a), cy - r * Math.sin(a)];
  }

  function gaugeSvg(score, band) {
    var cx = 160, cy = 132, r = 112;
    function ang(s) { return 180 - 1.8 * s; }
    function arc(a0, a1, color, cls, opacity) {
      var p0 = polar(cx, cy, r, a0), p1 = polar(cx, cy, r, a1);
      var large = (a0 - a1) > 180 ? 1 : 0;
      return '<path d="M ' + p0[0].toFixed(2) + " " + p0[1].toFixed(2) + " A " + r + " " + r + " 0 " + large + " 1 " +
        p1[0].toFixed(2) + " " + p1[1].toFixed(2) + '" fill="none" stroke-width="14" stroke-linecap="round"' +
        (cls ? ' class="' + cls + '"' : ' stroke="' + color + '"') + (opacity ? ' opacity="' + opacity + '"' : "") + "/>";
    }
    var parts = [arc(180, 0, null, "g-track")];
    parts.push(arc(ang(0), ang(40), "#3dce86", "", 0.85));
    parts.push(arc(ang(40), ang(60), "#e6b325", "", 0.9));
    parts.push(arc(ang(60), ang(80), "#ff8a4a", "", 0.95));
    parts.push(arc(ang(80), ang(100), "#ff6b7a", ""));
    var a = ang(score) * Math.PI / 180;
    var nx = cx + (r - 4) * Math.cos(a), ny = cy - (r - 4) * Math.sin(a);
    var bx = cx + 10 * Math.cos(a + Math.PI / 2), by = cy - 10 * Math.sin(a + Math.PI / 2);
    var qx = cx + 10 * Math.cos(a - Math.PI / 2), qy = cy - 10 * Math.sin(a - Math.PI / 2);
    parts.push('<polygon class="g-needle" points="' + nx.toFixed(2) + "," + ny.toFixed(2) + " " + bx.toFixed(2) + "," + by.toFixed(2) + " " + qx.toFixed(2) + "," + qy.toFixed(2) + '"/>');
    parts.push('<circle class="g-hub" cx="' + cx + '" cy="' + cy + '" r="7"/><circle class="g-hub-in" cx="' + cx + '" cy="' + cy + '" r="3.5"/>');
    [0, 40, 60, 80, 100].forEach(function (s) {
      var p = polar(cx, cy, r + 18, ang(s));
      parts.push('<text class="g-tick" x="' + p[0].toFixed(1) + '" y="' + p[1].toFixed(1) + '" text-anchor="middle" dominant-baseline="middle">' + s + "</text>");
    });
    return '<svg class="gauge-svg" viewBox="0 0 320 165" role="img" aria-label="Bitcoin conditions score ' +
      score.toFixed(1) + " out of 100, " + esc(String(band || "").toLowerCase()) + ' band">' + parts.join("") + "</svg>";
  }

  function fmtDateShort(iso) {
    var p = String(iso || "").split("-");
    if (p.length < 3) return iso;
    return MON[parseInt(p[1], 10) - 1] + " " + parseInt(p[2], 10);
  }

  function chartSvg(chart) {
    var dates = (chart && chart.dates) || [], score = (chart && chart.score) || [], price = (chart && chart.price) || [];
    var n = dates.length;
    if (n < 5) return "";
    var W = 360, H = 210, L = 46, R = 36, T = 16, B = 32;
    var pw = W - L - R, ph = H - T - B;
    var pr = price.filter(num);
    var lo = Math.min.apply(null, pr), hi = Math.max.apply(null, pr);
    var step = (hi - lo) > 80000 ? 40000 : 20000;
    var pmin = Math.floor(lo / step) * step, pmax = Math.ceil(hi / step) * step;
    if (pmax === pmin) pmax = pmin + step;
    function x(i) { return L + (i / (n - 1)) * pw; }
    function yp(v) { return T + ph - (v - pmin) / (pmax - pmin) * ph; }
    function ys(v) { return T + ph - v / 100 * ph; }
    function poly(arr, fn) {
      var out = [];
      for (var i = 0; i < n; i++) if (num(arr[i]) !== null) out.push(x(i).toFixed(2) + "," + fn(arr[i]).toFixed(2));
      return out.join(" ");
    }
    var els = [];
    for (var v = pmin; v <= pmax + 1; v += step) {
      var y = yp(v);
      els.push('<line class="c-grid" x1="' + L + '" x2="' + (W - R) + '" y1="' + y.toFixed(1) + '" y2="' + y.toFixed(1) + '"/>');
      els.push('<text class="c-tick" x="' + (L - 6) + '" y="' + y.toFixed(1) + '" text-anchor="end" dominant-baseline="middle">' + (v / 1000) + "k</text>");
    }
    [0, 50, 100].forEach(function (s) {
      els.push('<text class="c-tick" x="' + (W - R + 6) + '" y="' + ys(s).toFixed(1) + '" dominant-baseline="middle">' + s + "</text>");
    });
    [0, 0.25, 0.5, 0.75, 1].forEach(function (f) {
      var i = Math.round(f * (n - 1)), xx = x(i);
      var p = String(dates[i]).split("-");
      var lab = MON[parseInt(p[1], 10) - 1] + " ’" + p[0].slice(2);
      els.push('<line class="c-axis" x1="' + xx.toFixed(1) + '" x2="' + xx.toFixed(1) + '" y1="' + (T + ph) + '" y2="' + (T + ph + 4) + '"/>');
      els.push('<text class="c-tick" x="' + xx.toFixed(1) + '" y="' + (H - 8) + '" text-anchor="middle" style="font-family:var(--sans)">' + lab + "</text>");
    });
    els.push('<polyline class="c-price" points="' + poly(price, yp) + '"/>');
    els.push('<polyline class="c-score" points="' + poly(score, ys) + '"/>');
    var last = n - 1;
    if (num(price[last]) !== null) els.push('<circle class="c-dot-price" cx="' + x(last).toFixed(1) + '" cy="' + yp(price[last]).toFixed(1) + '" r="2.6"/>');
    if (num(score[last]) !== null) els.push('<circle class="c-dot-score" cx="' + x(last).toFixed(1) + '" cy="' + ys(score[last]).toFixed(1) + '" r="2.6"/>');
    return '<svg class="chart-svg" viewBox="0 0 360 210" role="img" aria-label="One-year chart of the conditions score and Bitcoin price">' + els.join("") + "</svg>";
  }

  function readingRow(r) {
    var na = r.status === "n/a" || num(r.percentile) === null;
    var stale = r.status === "stale";
    var off = na || stale;
    var cls = "reading" + (off ? " is-stale" : "");
    var note = r.note ? "<small>" + esc(r.note) + "</small>" : "";
    var chip = na ? '<span class="chip-na">n/a</span>' : (stale ? '<span class="chip-na">stale</span>' : "");
    var val = na ? '<span class="na">n/a</span>' : esc(r.value);
    var bar;
    if (na) {
      bar = '<div class="reading-bar"><div class="bar-track"></div><span class="bar-pct">n/a</span></div>';
    } else {
      var p = r.percentile;
      var label = Math.abs(p - Math.round(p)) < 0.05 ? String(Math.round(p)) : p.toFixed(1);
      bar = '<div class="reading-bar"><div class="bar-track"><div class="bar-fill" style="width:' + Math.max(0, Math.min(100, p)).toFixed(1) +
        "%;background:" + pctColor(p) + '"></div></div><span class="bar-pct">' + label + "</span></div>";
    }
    return '<div class="' + cls + '"><div class="reading-name">' + chip + esc(r.label) + note + '</div><div class="reading-val">' + val + "</div>" + bar + "</div>";
  }

  function nSiftText(d) {
    var tail = "";
    var na = 0;
    (d.groups || []).forEach(function (g) { (g.rows || []).forEach(function (r) { if (r.status === "n/a") na += 1; }); });
    if (na) tail = " " + (na === 3 ? "Three" : na) + " derivatives feeds are marked n/a and are left out of the average.";
    return "<b>" + d.n_extreme + " of " + d.n_sift + "</b> SIFT readings are in their most stressful 5% of history." + tail;
  }

  function renderBoard(d) {
    var score = d.composite;
    var btc = d.btc || {};
    var dir = d.direction || {};
    var h = "";
    h += '<section class="gauge-card" aria-labelledby="score-title">';
    h += '<h2 id="score-title" style="position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)">Composite score</h2>';
    h += gaugeSvg(score, d.band);
    h += '<p class="gauge-score">' + score.toFixed(1) + "</p>";
    h += '<p><span class="gauge-band ' + bandClass(d.band) + '">' + esc(d.band) + "</span></p>";
    if (dir.label) {
      h += '<div class="direction-row"><span class="dir-kicker">Possible direction</span><span class="dir-badge ' + dirClass(dir.label) + '">' + esc(dir.label) + "</span></div>";
      h += '<p class="dir-caption">' + esc(dir.caption || "A guide, not a forecast.") + "</p>";
    }
    h += '<p class="gauge-sub">' + nSiftText(d) + "</p>";
    h += '<dl class="fact-grid">';
    if (num(btc.price) !== null) h += "<div><dt>Bitcoin</dt><dd>" + money(btc.price) + "<small>Latest daily price</small></dd></div>";
    if (num(btc.drawdown_pct) !== null) {
      h += "<div><dt>Drawdown from ATH</dt><dd>" + btc.drawdown_pct.toFixed(1) + "%<small>ATH " + money(btc.ath) + " on " + esc(fmtLong(btc.ath_date)) +
        " · " + btc.days_since_ath + " days ago</small></dd></div>";
    }
    if (num(d.price_components_score) !== null) h += "<div><dt>Price components</dt><dd>" + d.price_components_score.toFixed(1) + "<small>Price and volatility readings</small></dd></div>";
    h += "<div><dt>Full board</dt><dd>" + score.toFixed(1) + "<small>" + d.n_inputs + " equal-weight inputs" + (d.analyst_included ? ", including an analyst stress read" : "") + "</small></dd></div>";
    h += "</dl></section>";

    h += '<section class="readings-card" aria-labelledby="readings-title"><h2 id="readings-title">Today\'s readings</h2>';
    h += "<p>Each bar is the expanding-history percentile: 0 = calm, 100 = more stressful than every prior day in the record. Higher is more stress, not a better score.</p>";
    (d.groups || []).forEach(function (g) {
      h += '<p class="group-label">' + esc(g.title) + "</p>";
      (g.rows || []).forEach(function (r) { h += readingRow(r); });
    });
    h += "</section>";

    var chart = chartSvg(d.chart);
    if (chart) {
      h += '<section class="chart-card" aria-labelledby="chart-title"><h2 id="chart-title">The last year</h2>';
      h += '<div class="chart-legend"><span><i class="swatch-score"></i>Conditions score (right axis)</span><span><i class="swatch-btc"></i>Bitcoin price (left axis)</span></div>';
      h += chart;
      if (d.chart && d.chart.note) h += '<p style="margin-top:0.5rem">' + esc(d.chart.note) + "</p>";
      h += "</section>";
    }

    if (dir.label && dir.description) {
      h += '<section class="note-card" aria-labelledby="dir-title"><h2 id="dir-title">How “Possible direction” is set</h2><p>' + esc(dir.description) + " A guide, not a forecast.</p></section>";
    }
    return h;
  }

  function fmtLong(iso) {
    var p = String(iso || "").split("-");
    if (p.length < 3) return iso || "";
    return MON[parseInt(p[1], 10) - 1] + " " + parseInt(p[2], 10) + ", " + p[0];
  }

  var FEED_NAMES = { price: "Bitcoin price", fear_greed_inv: "Fear & Greed", fng: "Fear & Greed", stables_30d: "Stablecoin supply", stables: "Stablecoin supply", vix: "VIX" };

  function freshNote(d) {
    var f = d.stale_feeds || [];
    if (!f.length) return "";
    var names = f.map(function (k) { return FEED_NAMES[k] || k; });
    return '<p class="cond-fresh">Some inputs came from older saved data today: ' + esc(names.join(", ")) + ". The score still uses the latest value we could load.</p>";
  }

  function renderHome(d) {
    var el = document.getElementById("conditions-home");
    if (!el || !d || num(d.composite) === null) return;
    var dir = d.direction || {};
    var btc = d.btc || {};
    var h = '<a class="conditions-home-card" href="conditions.html" aria-label="Bitcoin conditions board">';
    h += '<p class="card-kicker">Educational market context · research-only</p>';
    h += "<h2>Bitcoin conditions</h2>";
    h += '<div class="home-score-row"><span class="home-score">' + d.composite.toFixed(1) + '</span><span class="home-badges"><span class="gauge-band ' + bandClass(d.band) + '" style="margin:0">' + esc(d.band) + "</span>";
    if (dir.label) {
      h += '<span class="dir-kicker">Possible direction</span><span class="dir-badge ' + dirClass(dir.label) + '">' + esc(dir.label) + "</span>";
      h += '<span class="home-dir-caption">' + esc(dir.caption || "A guide, not a forecast.") + "</span>";
    }
    h += "</span></div>";
    var bits = [];
    bits.push("<b>" + d.n_extreme + " of " + d.n_sift + "</b> SIFT readings in their most stressful 5% of history");
    if (num(btc.price) !== null) bits.push("Bitcoin <b>" + money(btc.price) + "</b>");
    if (num(btc.drawdown_pct) !== null) bits.push("<b>" + btc.drawdown_pct.toFixed(1) + "%</b> from its high");
    h += '<p class="home-meta">' + bits.join(" · ") + "</p>";
    h += '<p class="home-cta">Open the board →</p>';
    h += '<p class="home-footer">Updated ' + esc(d.as_of_label || d.as_of_date || "") + ". A thermometer, not a forecast. Paper / educational only.</p>";
    h += "</a>";
    el.innerHTML = h;
    el.hidden = false;
  }

  function renderPage(d) {
    var mount = document.getElementById("cond-board");
    if (!mount) return;
    if (!d || num(d.composite) === null) throw new Error("bad data");
    mount.innerHTML = renderBoard(d);
    var stamp = document.getElementById("cond-stamp");
    if (stamp) stamp.innerHTML = "Readings as of <b>" + esc(d.as_of_label || d.as_of_date) + "</b>";
    var fresh = document.getElementById("cond-fresh");
    if (fresh) fresh.innerHTML = freshNote(d);
  }

  function failPage() {
    var mount = document.getElementById("cond-board");
    if (mount) mount.innerHTML = '<p class="cond-status">The Bitcoin conditions board could not load right now. Please try again later. It is educational context only, not a recommendation.</p>';
    var stamp = document.getElementById("cond-stamp");
    if (stamp) {
      stamp.textContent = "Readings unavailable";
      stamp.classList.add("stale");
    }
  }

  function boot() {
    var onPage = !!document.getElementById("cond-board");
    var onHome = !!document.getElementById("conditions-home");
    if (!onPage && !onHome) return;
    fetch(DATA_URL, { cache: "no-cache" })
      .then(function (r) {
        if (!r.ok) throw new Error("http " + r.status);
        return r.json();
      })
      .then(function (d) {
        if (onPage) renderPage(d);
        if (onHome) renderHome(d);
      })
      .catch(function () {
        if (onPage) failPage();
      });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
