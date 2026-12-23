/* Momentum Shield V1 detail page. Reads published paper results only. */
(function () {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function pct(v) {
    if (v == null || !isFinite(v)) return "—";
    var sign = v > 0.00005 ? "+" : v < -0.00005 ? "−" : "";
    return sign + (Math.abs(v) * 100).toFixed(2) + "%";
  }
  function money(v) {
    if (v == null || !isFinite(v)) return "—";
    return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function tone(v) {
    if (v == null || !isFinite(v) || Math.abs(v) < 0.00005) return "";
    return v > 0 ? "ms-up" : "ms-down";
  }
  function chart(seriesList) {
    var w = 640, h = 220, pad = 8;
    var values = [];
    seriesList.forEach(function (s) {
      (s.points || []).forEach(function (p) { if (isFinite(p.equity)) values.push(p.equity); });
    });
    if (values.length < 2) return '<p class="ms-note">Equity curve appears after marks are recorded.</p>';
    var min = Math.min.apply(null, values), max = Math.max.apply(null, values), span = max - min || 1;
    var paths = seriesList.map(function (s) {
      var pts = s.points || [];
      if (pts.length < 2) return "";
      var d = pts.map(function (p, i) {
        var x = pad + (i / (pts.length - 1)) * (w - pad * 2);
        var y = pad + (1 - (p.equity - min) / span) * (h - pad * 2);
        return (i ? "L" : "M") + x.toFixed(1) + " " + y.toFixed(1);
      }).join(" ");
      return '<path d="' + d + '" fill="none" stroke="' + s.color + '" stroke-width="2"/>';
    }).join("");
    return '<svg class="ms-chart" viewBox="0 0 ' + w + " " + h + '" role="img" aria-label="Equity curves">' + paths + "</svg>";
  }
  function metric(label, value, cls) {
    return "<div><dt>" + esc(label) + '</dt><dd class="' + (cls || "") + '">' + value + "</dd></div>";
  }
  function rows(items, cols) {
    if (!items || !items.length) return '<p class="ms-note">None recorded.</p>';
    var head = "<tr>" + cols.map(function (c) { return "<th>" + esc(c.label) + "</th>"; }).join("") + "</tr>";
    var body = items.map(function (item) {
      return "<tr>" + cols.map(function (c) { return "<td>" + c.cell(item) + "</td>"; }).join("") + "</tr>";
    }).join("");
    return '<div class="ms-scroll"><table>' + head + body + "</table></div>";
  }

  function render(doc) {
    var s = doc.strategy || {};
    var bt = doc.backtest || {};
    var primary = bt.primary || {};
    var host = document.getElementById("ms-app");
    var holdings = (s.state && s.state.holdings) || {};
    var holdRows = Object.keys(holdings).map(function (k) { return { symbol: k, qty: holdings[k] }; });
    if (!holdRows.length) holdRows = [{ symbol: "SGOV / cash", qty: "Defensive — no risk position" }];
    var signal = s.signal || {};
    var details = signal.details || {};
    var signalRows = Object.keys(details).map(function (k) {
      var d = details[k] || {};
      return {
        symbol: k,
        qualified: d.qualified ? "Yes" : "No",
        r6: d.ret_short,
        r12: d.ret_long,
        score: d.score
      };
    });
    var sens = bt.sensitivity || (doc.backtest && doc.backtest.sensitivity) || [];
    if (!sens.length && bt.primary) sens = [];
    var researchSens = (doc.backtest && doc.backtest.sensitivity) || [];
    host.innerHTML =
      '<section class="ms-hero">' +
        '<p class="ms-kicker">Paper Bot · Experimental</p>' +
        "<h1>SIFT Momentum Shield V1</h1>" +
        '<div class="ms-badges"><span class="ms-badge">Experimental</span><span class="ms-badge is-off">Copy trading disabled</span><span class="ms-badge is-off">Paper only</span></div>' +
        '<p class="ms-note">Forward book starts ' + esc(s.forward_start) + ". Opening balance is preserved. Losing results are never reset. Not financial advice.</p>" +
        '<dl class="ms-metrics">' +
          metric("Forward return", pct(s.return), tone(s.return)) +
          metric("Account balance", money(s.equity)) +
          metric("Market mode", esc(s.market_mode || "—")) +
          metric("Strategy status", esc(s.status || "—")) +
        "</dl>" +
      "</section>" +
      '<section class="ms-card"><h2>Forward equity</h2>' +
        chart([{ points: s.equity_curve || [], color: "#1f4e79" }]) +
        '<p class="ms-note">Forward marks only. The first point can be the opening $10,000 balance before the first session.</p>' +
      "</section>" +
      '<section class="ms-card"><h2>Holdings and latest signal</h2>' +
        rows(holdRows, [
          { label: "Holding", cell: function (r) { return esc(r.symbol); } },
          { label: "Quantity", cell: function (r) { return esc(r.qty); } }
        ]) +
        '<p class="ms-note">Signal date ' + esc(signal.signal_day || "—") + ". Selected: " + esc((signal.selected || []).join(", ") || "none — defensive") + ".</p>" +
        rows(signalRows, [
          { label: "Asset", cell: function (r) { return esc(r.symbol); } },
          { label: "Qualifies", cell: function (r) { return esc(r.qualified); } },
          { label: "6-month", cell: function (r) { return pct(r.r6); } },
          { label: "12-month", cell: function (r) { return pct(r.r12); } },
          { label: "Score", cell: function (r) { return pct(r.score); } }
        ]) +
      "</section>" +
      '<section class="ms-card"><h2>Historical backtest</h2>' +
        '<p class="ms-note"><strong>Historical backtest, not forward results.</strong> ' + esc(primary.window_note || bt.data_source || "") + "</p>" +
        '<dl class="ms-metrics">' +
          metric("Annualized", pct(primary.cagr), tone(primary.cagr)) +
          metric("Total return", pct(primary.total_return), tone(primary.total_return)) +
          metric("Max drawdown", pct(primary.max_drawdown), "ms-down") +
          metric("Sharpe", primary.sharpe == null ? "—" : Number(primary.sharpe).toFixed(2)) +
          metric("Worst year", esc((primary.worst_year || "—") + " " + pct(primary.worst_year_return))) +
          metric("Ending balance", money(primary.ending)) +
          metric("SPY ending", money(primary.benchmark_spy && primary.benchmark_spy.ending)) +
          metric("QQQ ending", money(primary.benchmark_qqq && primary.benchmark_qqq.ending)) +
        "</dl>" +
        chart([
          { points: (s.backtest && s.backtest.equity_curve) || [], color: "#1f4e79" },
          { points: (s.backtest && s.backtest.benchmark_curve) || [], color: "#8a5a00" },
          { points: (s.backtest && s.backtest.benchmark_qqq_curve) || [], color: "#067647" }
        ]) +
        '<p class="ms-note">Blue: Momentum Shield. Gold: SPY buy-and-hold. Green: QQQ buy-and-hold. Dividends are included. Window ' + esc(primary.start) + " to " + esc(primary.end) + ". Halted: " + (primary.halted || bt.halted ? "yes" : "no") + ".</p>" +
      "</section>" +
      '<section class="ms-card"><h2>Other historical windows</h2>' +
        windowBlock("In-sample through 2019", bt.in_sample) +
        windowBlock("Continuous path from 2020", bt.out_of_sample_continuous, "The primary book had already halted, so this slice is mostly defensive yield.") +
        windowBlock("Fresh $10,000 start in 2020", bt.out_of_sample_fresh_start) +
        windowBlock("Live SGOV instruments", bt.live_sgov) +
      "</section>" +
      '<section class="ms-card"><h2>Walk-forward calendar years</h2>' +
        '<p class="ms-note">Frozen rule, not re-fit. Years after a halt mostly reflect the defensive asset.</p>' +
        rows(Object.keys(bt.walk_forward_years || {}).map(function (y) { return { year: y, ret: bt.walk_forward_years[y] }; }), [
          { label: "Year", cell: function (r) { return esc(r.year); } },
          { label: "Return", cell: function (r) { return '<span class="' + tone(r.ret) + '">' + pct(r.ret) + "</span>"; } }
        ]) +
      "</section>" +
      '<section class="ms-card"><h2>Parameter sensitivity</h2>' +
        '<p class="ms-note">Neighbor checks only. The frozen defaults were not replaced by the best historical cell.</p>' +
        rows(researchSens, [
          { label: "Cell", cell: function (r) { return esc(r.label) + (r.frozen_default ? " · frozen" : ""); } },
          { label: "Annualized", cell: function (r) { return pct(r.cagr); } },
          { label: "Max DD", cell: function (r) { return pct(r.max_drawdown); } },
          { label: "Ending", cell: function (r) { return money(r.ending); } }
        ]) +
      "</section>" +
      '<section class="ms-card"><h2>Forward trade history</h2>' +
        rows(s.forward_fills || [], [
          { label: "Date", cell: function (r) { return esc(r.timestamp); } },
          { label: "Side", cell: function (r) { return esc(r.side); } },
          { label: "Symbol", cell: function (r) { return esc(r.symbol); } },
          { label: "Price", cell: function (r) { return esc(r.price); } }
        ]) +
      "</section>" +
      '<section class="ms-card"><h2>Copy trading</h2>' +
        '<p>Copy trading is disabled. Qualification needs 365 forward days, a positive return that beats SPY, no 10% forward drawdown breach, no halt, and at least 15 closed trades.</p>' +
        '<p class="ms-note">' + esc(((s.copy_trading && s.copy_trading.reasons) || []).join(" ")) + "</p>" +
        '<p><button type="button" disabled>Copy trading unavailable</button></p>' +
      "</section>" +
      '<section class="ms-card"><h2>Rules</h2><ul>' +
        (s.rules || []).map(function (r) { return "<li>" + esc(r) + "</li>"; }).join("") +
      "</ul></section>";
  }

  function windowBlock(title, block, extra) {
    if (!block) return "";
    return "<h3>" + esc(title) + "</h3>" +
      '<p class="ms-note">' + esc(block.window_note || extra || "") + "</p>" +
      "<p>" + esc(block.start) + " to " + esc(block.end) + " · ending " + money(block.ending) +
      " · annualized " + pct(block.cagr) + " · max drawdown " + pct(block.max_drawdown) +
      " · Sharpe " + (block.sharpe == null ? "—" : Number(block.sharpe).toFixed(2)) +
      (block.halted ? " · halted" : "") + "</p>";
  }

  fetch("data/momentum_shield.json", { cache: "no-cache" })
    .then(function (r) { if (!r.ok) throw new Error("missing"); return r.json(); })
    .then(render)
    .catch(function () {
      document.getElementById("ms-app").innerHTML = "<p>Momentum Shield results could not be loaded.</p>";
    });
})();
