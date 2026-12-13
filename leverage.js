/* SIFT Leverage Lab (leverage.html). Research-only, paper only, new experiment. Reads window.LEVERAGE_LAB (data/leverage_lab.js).
   Nothing here feeds rankings, desk scoring, home leaders or Live View. */
(function () {
  "use strict";
  var D = window.LEVERAGE_LAB;
  var $ = function (id) { return document.getElementById(id); };
  var LEV_COLORS = { "1": "#121820", "2": "#1a4f8c", "3": "#0f766e", "5": "#8a5a00", "10": "#d9480f", "25": "#c0162c" };
  var PAIR_COLORS = ["#1a4f8c", "#c0162c"];
  var NAMES = { "LL-1": "BTC perp hold (ladder)", "LL-2": "Funding carry", "LL-3": "Breakout scalp", "LL-4": "Leveraged dip buy" };
  var RULES = {
    "LL-1": ["Open a BTC perp long with $10,000 isolated margin at the chosen leverage on the start day.", "Never rebalance, add or stop out. Funding is paid out of the margin.", "Liquidation ends the run: the margin is gone and there is no re-entry."],
    "LL-2": ["Buy spot BTC and short the same amount of BTC perp. The short leg runs at 2x or 3x.", "Collect funding when longs pay shorts; pay it when funding turns negative. Always on.", "Rebalance when BTC moves half-way to the short's liquidation price (25% at 2x, 16.7% at 3x)."],
    "LL-3": ["Watch BTC, ETH, SOL, XRP and DOGE perps on 1-hour bars.", "Go long when a bar closes above the prior 24-hour high on more than 2x average volume.", "Margin is 10% of the account at 10x or 25x. Stop -2%, target +6%, time exit after 24 hours."],
    "LL-4": ["Only when BTC closes above its 200-day average.", "Buy when BTC closes at least 10% below its 20-day high. Margin is 25% of the account at 3x or 5x.", "Sell at the old 20-day high, at a -8% stop, or after 30 days."]
  };
  var REPO = "https://github.com/butlerwake-alt/sift/blob/main/leverage_lab/specs/";

  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function num(v, d) { return Math.abs(v).toFixed(d == null ? 1 : d); }
  function pct(v, d) { if (v == null || isNaN(v)) return "\u2014"; return (v > 0 ? "+" : v < 0 ? "\u2212" : "") + num(v, d) + "%"; }
  function cls(v) { return v == null ? "" : v > 0 ? "lv-up" : v < 0 ? "lv-down" : ""; }
  function usd(v) {
    if (v == null || isNaN(v)) return "\u2014";
    if (v <= 0) return "$0";
    if (v >= 1e6) return "$" + (v / 1e6).toFixed(2) + "M";
    if (v >= 1e5) return "$" + Math.round(v / 1e3) + "k";
    return "$" + Math.round(v).toLocaleString("en-US");
  }
  function ms(t) { return typeof t === "string" ? Date.parse(t + "T00:00:00Z") : (t > 1e11 ? t : t * 1000); }
  var MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function dfmt(t) { if (t == null) return "\u2014"; var d = new Date(ms(t)); return MON[d.getUTCMonth()] + " " + d.getUTCDate() + ", " + d.getUTCFullYear(); }
  function liqDist(L) { var m = D.model.mmr; return (1 - (1 - 1 / L) / (1 - m)) * 100; }

  /* Log-scale equity chart. series: [{label, color, pts: [[t, v]], liqT}] */
  function chart(series, o) {
    o = o || {};
    var W = Math.max(300, Math.round(o.w || 640)), H = o.h || 280, pl = 50, pr = 10, pt = 10, pb = 24, floor = o.floor || 100;
    var t0 = Infinity, t1 = -Infinity, v0 = Infinity, v1 = -Infinity;
    series.forEach(function (s) { s.pts.forEach(function (p) { var t = ms(p[0]); t0 = Math.min(t0, t); t1 = Math.max(t1, t); var v = Math.max(p[1], floor); v0 = Math.min(v0, v); v1 = Math.max(v1, v); }); });
    if (!isFinite(t0)) return '<p class="lv-empty">No data yet.</p>';
    v0 = Math.min(v0, 10000); v1 = Math.max(v1, 10000);
    var l0 = Math.log10(v0) - 0.05, l1 = Math.log10(v1) + 0.05; if (t1 === t0) t1 = t0 + 864e5;
    var X = function (t) { return pl + (W - pl - pr) * (ms(t) - t0) / (t1 - t0); };
    var Y = function (v) { return pt + (H - pt - pb) * (1 - (Math.log10(Math.max(v, floor)) - l0) / (l1 - l0)); };
    var g = "";
    for (var e = Math.ceil(l0); e <= Math.floor(l1); e++) {
      [1, 3].forEach(function (k) {
        var v = k * Math.pow(10, e); if (Math.log10(v) < l0 || Math.log10(v) > l1) return;
        var y = Y(v).toFixed(1);
        g += '<line x1="' + pl + '" x2="' + (W - pr) + '" y1="' + y + '" y2="' + y + '" class="lv-grid"/>' +
             '<text x="' + (pl - 6) + '" y="' + y + '" class="lv-ax" text-anchor="end" dominant-baseline="middle">' + usd(v) + "</text>";
      });
    }
    var y0 = new Date(t0).getUTCFullYear(), y1 = new Date(t1).getUTCFullYear(), step = y1 - y0 > 4 ? 1 : 1;
    if (y1 - y0 < 1) {
      for (var m = 0; m < 400; m++) { var dt = Date.UTC(y0, new Date(t0).getUTCMonth() + m, 1); if (dt > t1) break; if (dt < t0) continue; var x = X(dt).toFixed(1); g += '<text x="' + x + '" y="' + (H - 6) + '" class="lv-ax" text-anchor="middle">' + MON[new Date(dt).getUTCMonth()] + "</text>"; }
    } else {
      for (var yr = y0 + 1; yr <= y1; yr += step) { var xx = X(Date.UTC(yr, 0, 1)).toFixed(1); g += '<line x1="' + xx + '" x2="' + xx + '" y1="' + pt + '" y2="' + (H - pb) + '" class="lv-grid lv-grid-v"/><text x="' + xx + '" y="' + (H - 6) + '" class="lv-ax" text-anchor="middle">' + yr + "</text>"; }
    }
    var by = Y(10000).toFixed(1);
    g += '<line x1="' + pl + '" x2="' + (W - pr) + '" y1="' + by + '" y2="' + by + '" class="lv-base"/>';
    var lines = "", marks = "";
    series.forEach(function (s) {
      var d = s.pts.map(function (p, i) { return (i ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1); }).join("");
      lines += '<path d="' + d + '" fill="none" stroke="' + s.color + '" stroke-width="' + (s.w || 1.7) + '" stroke-linejoin="round" stroke-linecap="round"/>';
      (s.liqTs || (s.liqT ? [s.liqT] : [])).forEach(function (lt) {
        var x = X(lt), yv = s.ruin ? Y(floor) : (function () { var best = s.pts[0]; s.pts.forEach(function (p) { if (Math.abs(ms(p[0]) - ms(lt)) < Math.abs(ms(best[0]) - ms(lt))) best = p; }); return Y(best[1]); })();
        marks += '<g class="lv-liq" transform="translate(' + x.toFixed(1) + " " + yv.toFixed(1) + ')"><circle r="5.5" fill="#fff" stroke="' + s.color + '" stroke-width="1.6"/><path d="M-2.6 -2.6L2.6 2.6M2.6 -2.6L-2.6 2.6" stroke="' + s.color + '" stroke-width="1.6"/><title>' + esc(s.label) + " liquidated " + dfmt(lt) + "</title></g>";
      });
    });
    return '<svg class="lv-svg" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(o.aria || "Equity chart, log scale") + '" width="' + W + '" height="' + H + '">' + g + lines + marks + "</svg>";
  }
  function legend(series) {
    return '<ul class="lv-legend">' + series.map(function (s) {
      return '<li><i style="background:' + s.color + '"></i><b>' + esc(s.label) + "</b> " + (s.note ? '<span class="' + (s.noteCls || "") + '">' + esc(s.note) + "</span>" : "") + "</li>";
    }).join("") + "</ul>";
  }
  function badge(text, kind) { return '<span class="lv-badge ' + (kind || "") + '">' + esc(text) + "</span>"; }

  /* ---------- hero ---------- */
  function hero() {
    $("lv-pills").innerHTML = badge("Paper only", "warn") + badge("Research-only", "bad") + badge("New experiment", "") + badge("Not in rankings", "");
    $("lv-asof").textContent = "Backtest through " + dfmt(D.backtestWindowEnd) + " \u00b7 forward paper tracking from " + dfmt(D.forwardStart) + " \u00b7 updated " + D.lastUpdatedET;
  }

  /* ---------- takeaways ---------- */
  function V(id) { for (var i = 0; i < D.variants.length; i++) if (D.variants[i].id === id) return D.variants[i]; return null; }
  function takeaways() {
    var p20 = D.ladderPaths["2020-01-01"], p23 = D.ladderPaths["2023-01-01"];
    var dead = Object.keys(p20).filter(function (L) { return p20[L].liq_t; });
    var r25 = D.ruinTable.filter(function (r) { return r.lev === 25; })[0] || {};
    var c3 = V("LL-2-3x"), s25 = V("LL-3-25x"), d5 = V("LL-4-5x");
    var items = [
      "<b>Hold Bitcoin with leverage from Jan 2020 and every level died.</b> " + dead.length + " of 6 ladder rungs were liquidated: 25x on " + dfmt(p20["25"].liq_t) + ", 2x to 10x in the March 2020 crash, and even 1x by " + dfmt(p20["1"].liq_t) + ". A perp long pays funding on a position that grew about 6x, and that bill ate the margin.",
      "<b>Start in Jan 2023 instead and 25x turned $10,000 into " + usd(p23["25"].m.end) + ".</b> That is the \u201cit works for some people\u201d story, and it is mostly the start date. Across " + r25.starts + " monthly starts, 25x was liquidated within 30 days " + r25.within30 + "% of the time.",
      "<b>The one leveraged idea that made money was the funding carry</b> (" + pct(c3.cagr) + " a year at 3x, max drawdown " + num(c3.max_dd) + "%). Even this hedged trade had its short leg liquidated " + c3.liquidations + " times by sudden wicks.",
      "<b>The 25x breakout scalp:</b> " + s25.share_ge_100pct + "% of its " + s25.trades + " trades looked like the screenshot (+100% or more on margin), but the win rate was " + s25.win_rate + "% and the account was down to " + usd(s25.end) + " by " + dfmt(s25.ruin_t) + ".",
      "<b>Leveraged dip buying lost money</b> at both 3x and 5x (" + pct(d5.cagr) + " a year at 5x, max drawdown " + num(d5.max_dd) + "%). No variant passed the preregistered test, and none would pass SIFT's 10% drawdown rule."
    ];
    $("lv-takeaways").innerHTML = "<ul>" + items.map(function (t) { return "<li>" + t + "</li>"; }).join("") + "</ul>";
  }

  /* ---------- ladder ---------- */
  var ladderStart = "2020-01-01";
  function ladder() {
    var starts = Object.keys(D.ladderPaths);
    $("lv-ladder-chips").innerHTML = starts.map(function (s) {
      return '<button type="button" class="lv-chip" data-start="' + s + '" aria-pressed="' + (s === ladderStart) + '">Start ' + MON[new Date(ms(s)).getUTCMonth()] + " " + s.slice(0, 4) + "</button>";
    }).join("");
    var P = D.ladderPaths[ladderStart], levs = ["1", "2", "3", "5", "10", "25"];
    var series = levs.map(function (L) {
      var p = P[L];
      return { label: L + "x", color: LEV_COLORS[L], pts: p.curve, liqT: p.liq_t, ruin: true, w: L === "1" ? 2.2 : 1.6,
        note: p.liq_t ? "liquidated " + dfmt(p.liq_t) : usd(p.m.end), noteCls: p.liq_t ? "lv-down" : (p.m.end >= 10000 ? "lv-up" : "lv-down") };
    });
    var lc = $("lv-ladder-chart"), narrow = lc.clientWidth < 560;
    lc.innerHTML = chart(series, { w: lc.clientWidth, h: narrow ? 280 : 340, aria: "BTC perp buy-and-hold at six leverage levels, log scale, from " + dfmt(ladderStart) }) + legend(series);
    var rows = levs.map(function (L) {
      var p = P[L], m = p.m;
      return "<tr><th scope=\"row\"><i class=\"lv-sw\" style=\"background:" + LEV_COLORS[L] + "\"></i>" + L + "x</th><td>" + num(liqDist(+L), 1) + "%</td><td>" + usd(p.liq_px_at_entry) + "</td><td class=\"" + (m.end >= 10000 ? "lv-up" : "lv-down") + "\">" + usd(m.end) + "</td><td class=\"" + cls(m.cagr) + "\">" + pct(m.cagr) + "</td><td>" + num(m.max_dd) + "%</td><td>" + (p.liq_t ? '<span class="lv-down">' + dfmt(p.liq_t) + "</span>" : "Survived") + "</td></tr>";
    }).join("");
    $("lv-ladder-table").innerHTML = '<table class="lv-table"><thead><tr><th scope="col">Leverage</th><th scope="col">Drop to liquidation</th><th scope="col">Liquidation price</th><th scope="col">End value</th><th scope="col">CAGR</th><th scope="col">Max DD</th><th scope="col">Liquidated</th></tr></thead><tbody>' + rows + "</tbody></table>";
    var ru = D.ruinTable.map(function (r) {
      function c(v) { return '<td class="' + (v >= 50 ? "lv-down" : "") + '">' + v + "%</td>"; }
      return "<tr><th scope=\"row\"><i class=\"lv-sw\" style=\"background:" + LEV_COLORS[r.lev] + "\"></i>" + r.lev + "x</th>" + c(r.within7) + c(r.within30) + c(r.within90) + c(r.within365) + c(r.ever) + "<td>" + (r.median_days == null ? "\u2014" : r.median_days + " days") + "</td></tr>";
    }).join("");
    $("lv-ruin").innerHTML = '<table class="lv-table"><thead><tr><th scope="col">Leverage</th><th scope="col">Within 7 days</th><th scope="col">Within 30 days</th><th scope="col">Within 90 days</th><th scope="col">Within 1 year</th><th scope="col">Ever (to ' + dfmt(D.backtestWindowEnd) + ')</th><th scope="col">Median time to liquidation</th></tr></thead><tbody>' + ru + "</tbody></table>";
  }

  /* ---------- explainer ---------- */
  function explainer() {
    var levs = [2, 3, 5, 10, 20, 25, 50, 100];
    $("lv-liq-table").innerHTML = '<table class="lv-table lv-table-sm"><thead><tr><th scope="col">Leverage</th><th scope="col">Margin as % of position</th><th scope="col">Move against you that liquidates</th></tr></thead><tbody>' +
      levs.map(function (L) { return "<tr><th scope=\"row\">" + L + "x</th><td>" + num(100 / L, L >= 50 ? 1 : 1) + "%</td><td class=\"" + (L >= 10 ? "lv-down" : "") + "\">" + num(liqDist(L), 2) + "%</td></tr>"; }).join("") + "</tbody></table>";
    var slider = $("lv-slider"), out = $("lv-slider-out");
    function upd() { var L = +slider.value; out.innerHTML = "<b>" + L + "x</b>: a <b class=\"lv-down\">" + num(liqDist(L), 2) + "%</b> move against you wipes out the margin. A $1,000 margin controls a " + usd(1000 * L) + " position."; }
    slider.addEventListener("input", upd); upd();
  }

  /* ---------- strategy table ---------- */
  function table() {
    var rows = D.variants.map(function (v) {
      var verdict = v.pass === null ? badge("Benchmark", "") : v.pass ? badge("Pass", "ok") : badge("Fail", "bad");
      return "<tr><th scope=\"row\">" + esc(NAMES[v.spec]) + ' <span class="lv-id">' + esc(v.id) + "</span></th><td>" + v.lev + "x</td><td class=\"" + cls(v.cagr) + "\">" + pct(v.cagr) + "</td><td>" + num(v.max_dd) + "%</td><td>" + v.sharpe.toFixed(2) + "</td><td class=\"" + (v.liquidations ? "lv-down" : "") + "\">" + v.liquidations + "</td><td>" + (v.trades != null ? v.trades : "\u2014") + "</td><td>" + (v.win_rate != null ? v.win_rate + "%" : "\u2014") + "</td><td>" + v.dsr_prob.toFixed(2) + "</td><td>" + verdict + "</td></tr>";
    }).join("");
    $("lv-table").innerHTML = '<table class="lv-table"><thead><tr><th scope="col">Strategy (all Research-only)</th><th scope="col">Lev</th><th scope="col">CAGR</th><th scope="col">Max DD</th><th scope="col">Sharpe</th><th scope="col">Liquidations</th><th scope="col">Trades</th><th scope="col">Win rate</th><th scope="col">Deflated Sharpe</th><th scope="col">Verdict</th></tr></thead><tbody>' + rows + "</tbody></table>";
  }

  /* ---------- strategy cards ---------- */
  function cards() {
    var html = ["LL-1", "LL-2", "LL-3", "LL-4"].map(function (k) {
      var sp = D.specs[k] || {}, vs = D.variants.filter(function (v) { return v.spec === k; });
      var body = "";
      if (k === "LL-1") {
        body = '<p class="lv-note">The chart above is this strategy. Six leverage levels, same signal.</p>';
      } else {
        var series = vs.map(function (v, i) { return { label: v.lev + "x", color: PAIR_COLORS[i], pts: v.curve, liqTs: v.liq_ts || null, ruin: false, note: usd(v.end) + " \u00b7 " + pct(v.cagr) + "/yr", noteCls: v.end >= 10000 ? "lv-up" : "lv-down" }; });
        var cw = Math.max(280, ($("lv-cards").clientWidth || 640) / (window.innerWidth >= 900 ? 2 : 1) - 26);
        body = chart(series, { w: cw, h: 210, aria: NAMES[k] + " equity, log scale" }) + legend(series);
        body += '<div class="lv-stats">' + vs.map(function (v) {
          var extra = v.trades != null ? "<span>" + v.trades + " trades \u00b7 win " + v.win_rate + "% \u00b7 PF " + (v.profit_factor == null ? "\u2014" : v.profit_factor) + "</span>" : "<span>" + v.rebalances + " rebalances \u00b7 funding " + usd(v.funding_net) + " \u00b7 fees " + usd(v.fees) + "</span>";
          return '<div class="lv-stat"><b>' + v.lev + "x</b><span>Max DD " + num(v.max_dd) + "% \u00b7 liquidations " + v.liquidations + "</span>" + extra + "</div>";
        }).join("") + "</div>";
      }
      return '<article class="lv-card" id="' + k.toLowerCase() + '"><header><p class="lv-cat">' + esc(sp.category) + '</p><h3>' + esc(NAMES[k]) + ' <span class="lv-id">' + k + '</span></h3><p class="lv-badges">' + badge("Research-only", "bad") + badge("New experiment", "") + '</p></header>' +
        '<p class="lv-why"><b>Why we picked this:</b> ' + esc(sp.why) + "</p>" +
        "<ul class=\"lv-rules\">" + RULES[k].map(function (r) { return "<li>" + esc(r) + "</li>"; }).join("") + "</ul>" + body +
        '<p class="lv-hash">Preregistered spec <a href="' + REPO + esc(sp.file) + '" rel="noopener">' + esc(sp.file) + '</a> \u00b7 sha256 <code>' + esc((sp.sha256 || "").slice(0, 16)) + "\u2026</code></p></article>";
    }).join("");
    $("lv-cards").innerHTML = html;
  }

  /* ---------- forward ---------- */
  function forward() {
    var f = D.forward || {}, ids = Object.keys(f);
    if (!ids.length) {
      $("lv-forward").innerHTML = '<p class="lv-empty"><b>Forward paper tracking starts ' + dfmt(D.forwardStart) + ".</b> Every variant gets a fresh simulated $10,000 on the same frozen rules. " + esc((D.notes || []).join(" ")) + "</p>";
      return;
    }
    var rows = D.variants.map(function (v) {
      var x = f[v.id]; if (!x) return "";
      return "<tr><th scope=\"row\">" + esc(NAMES[v.spec]) + ' <span class="lv-id">' + v.id + "</span></th><td>" + x.marks + "</td><td class=\"" + (x.end >= 10000 ? "lv-up" : "lv-down") + "\">" + usd(x.end) + "</td><td class=\"" + cls(x.ret) + "\">" + pct(x.ret, 2) + "</td><td>" + (x.max_dd == null ? "\u2014" : num(x.max_dd) + "%") + "</td><td class=\"" + (x.liquidations ? "lv-down" : "") + "\">" + x.liquidations + "</td><td>" + (x.trades == null ? "\u2014" : x.trades) + "</td><td>" + (x.open ? esc(x.open.sym.replace("USDT", "")) + " since " + dfmt(x.open.since) : "\u2014") + "</td></tr>";
    }).join("");
    $("lv-forward").innerHTML = '<div class="lv-scroll"><table class="lv-table"><thead><tr><th scope="col">Variant</th><th scope="col">Daily marks</th><th scope="col">Value</th><th scope="col">Return</th><th scope="col">Max DD</th><th scope="col">Liquidations</th><th scope="col">Trades</th><th scope="col">Open</th></tr></thead><tbody>' + rows + "</tbody></table></div>";
  }

  /* ---------- method ---------- */
  function method() {
    var m = D.model;
    var hashes = Object.keys(D.specs).map(function (k) { var s = D.specs[k]; return "<li><a href=\"" + REPO + esc(s.file) + "\" rel=\"noopener\">" + esc(s.file) + "</a><br><code>" + esc(s.sha256) + "</code></li>"; }).join("");
    $("lv-method").innerHTML =
      "<ul>" +
      "<li><b>Model.</b> USDT-margined perpetuals, isolated margin. Taker fee " + (m.fee * 100).toFixed(2) + "% a side (spot leg " + (m.spotFee * 100).toFixed(2) + "%), slippage " + (m.slipMajor * 100).toFixed(2) + "% on BTC/ETH and " + (m.slipAlt * 100).toFixed(2) + "% on other coins. Real 8-hour funding from the history. Liquidation when margin plus open profit, minus funding paid, falls to a " + (m.mmr * 100).toFixed(1) + "% maintenance margin, checked against each bar's low (high for shorts). A liquidation loses the whole position margin.</li>" +
      "<li><b>Preregistered.</b> All four specs were frozen and sha256-hashed before any backtest. " + D.deflated.N + " variants were tried in total and every one is shown. Deflated Sharpe uses N = " + D.deflated.N + " trials; the bar a strategy has to beat is an annual Sharpe of " + D.deflated.sr0_annual.toFixed(2) + ". That bar is high because the ladder's short-lived rungs spread the trial Sharpes wide; no verdict depends on it, since every variant already fails the zero-liquidation or Sharpe test.</li>" +
      "<li><b>Data.</b> " + D.sources.map(esc).join("; ") + ". Daily data through " + dfmt(D.dataThrough.daily) + ".</li>" +
      "<li><b>Not available.</b> " + D.unavailable.map(esc).join("; ") + ".</li>" +
      "<li><b>Walled off.</b> These strategies are not in data.js, the rankings, desk scoring, the home page or Live View. They can never be marked Eligible. SIFT's no-leverage rule still applies everywhere else.</li>" +
      "</ul><h3 class=\"lv-h3\">Spec hashes (sha256)</h3><ul class=\"lv-hashes\">" + hashes + "</ul>";
  }

  function init() {
    if (!D) { $("lv-takeaways").innerHTML = '<p class="lv-empty">Leverage Lab data did not load. Try a refresh.</p>'; return; }
    hero(); takeaways(); ladder(); explainer(); table(); cards(); forward(); method();
    $("lv-ladder-chips").addEventListener("click", function (e) {
      var b = e.target.closest("[data-start]"); if (!b) return; ladderStart = b.getAttribute("data-start"); ladder();
    });
    var rw = window.innerWidth, tmr = null;
    window.addEventListener("resize", function () { if (Math.abs(window.innerWidth - rw) < 40) return; rw = window.innerWidth; clearTimeout(tmr); tmr = setTimeout(function () { ladder(); cards(); }, 150); });
    window.__lvReady = true;
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
