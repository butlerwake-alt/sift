(function () {
  "use strict";

  function pct(v) {
    if (v == null || !isFinite(v)) return "—";
    var n = v * 100;
    return (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n).toFixed(2) + "%";
  }
  function cls(v) {
    if (v == null || !isFinite(v) || Math.abs(v) < 0.0000005) return "";
    return v > 0 ? "bs-up" : "bs-down";
  }
  function money(v) {
    if (v == null || !isFinite(v)) return "—";
    return Number(v).toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 });
  }
  function cap(v) {
    if (v == null || !isFinite(v)) return "—";
    if (v >= 1e9) return "$" + (v / 1e9).toFixed(2) + "B";
    if (v >= 1e6) return "$" + (v / 1e6).toFixed(1) + "M";
    return money(v);
  }
  function el(tag, attrs, text) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    if (text != null) node.textContent = text;
    return node;
  }
  function load(url) {
    return fetch(url, { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error(url);
      return r.json();
    });
  }

  function renderList() {
    var mount = document.getElementById("bs-list");
    if (!mount) return;
    Promise.all([
      load("data/buy_signals/registry_index.json"),
      load("data/buy_signals/marks.json").catch(function () { return { signals: {} }; }),
      load("data/buy_signals/summary.json").catch(function () { return {}; })
    ]).then(function (parts) {
      var index = parts[0];
      var marks = parts[1].signals || {};
      var sort = (document.getElementById("bs-sort") || {}).value || "newest";
      var rows = [];
      return Promise.all((index.signals || []).map(function (item) {
        return load("data/buy_signals/registry/" + item.id + ".json").then(function (sig) {
          rows.push({ sig: sig, mark: marks[sig.id] || {} });
        });
      })).then(function () {
        rows.sort(function (a, b) {
          if (sort === "return_desc") return (b.mark.forward_return ?? -999) - (a.mark.forward_return ?? -999);
          if (sort === "return_asc") return (a.mark.forward_return ?? 999) - (b.mark.forward_return ?? 999);
          if (sort === "score") return (b.sig.opportunity_score || 0) - (a.sig.opportunity_score || 0);
          if (sort === "mcap") return (b.sig.market_cap_at_entry || 0) - (a.sig.market_cap_at_entry || 0);
          return String(b.sig.signal_date).localeCompare(String(a.sig.signal_date));
        });
        mount.textContent = "";
        if (!rows.length) {
          mount.appendChild(el("p", { class: "bs-empty" }, "No qualifying buy signals have been recorded yet. Watchlist names are listed separately and are not signals."));
          return;
        }
        rows.forEach(function (row) {
          var a = el("a", { class: "bs-row", href: "buy-signal.html?id=" + encodeURIComponent(row.sig.id) });
          a.appendChild(el("div", { class: "bs-ticker" }, row.sig.ticker));
          var mid = el("div");
          mid.appendChild(el("div", {}, row.sig.company));
          mid.appendChild(el("div", { class: "bs-meta" }, (row.sig.signal_date || "") + " · entry " + money(row.sig.paper_entry_price) + " · score " + row.sig.opportunity_score));
          a.appendChild(mid);
          var right = el("div", { class: "bs-num" });
          right.appendChild(el("div", { class: cls(row.mark.forward_return) }, pct(row.mark.forward_return)));
          right.appendChild(el("div", { class: "bs-meta" }, money(row.mark.current_price) + " · " + (row.mark.status || row.sig.status || "")));
          a.appendChild(right);
          mount.appendChild(a);
        });
      });
    }).catch(function () {
      mount.textContent = "";
      mount.appendChild(el("p", { class: "bs-empty" }, "Signal list unavailable."));
    });
  }

  function drawChart(canvas, chart) {
    if (!canvas || !chart || !chart.points || chart.points.length < 2) return;
    var ctx = canvas.getContext("2d");
    var w = canvas.width = canvas.clientWidth * 2;
    var h = canvas.height = 480;
    ctx.clearRect(0, 0, w, h);
    var pts = chart.points;
    var closes = pts.map(function (p) { return p.close; });
    var min = Math.min.apply(null, closes);
    var max = Math.max.apply(null, closes);
    var span = max - min || 1;
    ctx.strokeStyle = "#1a4f8c";
    ctx.lineWidth = 2;
    ctx.beginPath();
    pts.forEach(function (p, i) {
      var x = 20 + (i / (pts.length - 1)) * (w - 40);
      var y = 20 + (1 - (p.close - min) / span) * (h - 40);
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();
    if (chart.entry_date) {
      var idx = pts.findIndex(function (p) { return p.date >= chart.entry_date; });
      if (idx >= 0) {
        var x = 20 + (idx / (pts.length - 1)) * (w - 40);
        ctx.strokeStyle = "#ac7727";
        ctx.beginPath();
        ctx.moveTo(x, 10);
        ctx.lineTo(x, h - 10);
        ctx.stroke();
      }
    }
  }

  function renderDetail() {
    var mount = document.getElementById("bs-detail");
    if (!mount) return;
    var id = new URLSearchParams(location.search).get("id");
    if (!id) {
      mount.appendChild(el("p", { class: "bs-empty" }, "Select a signal from the Buy Signals list."));
      return;
    }
    Promise.all([
      load("data/buy_signals/registry/" + id + ".json"),
      load("data/buy_signals/marks.json").catch(function () { return { signals: {} }; }),
      load("data/buy_signals/charts/" + id + ".json").catch(function () { return null; })
    ]).then(function (parts) {
      var sig = parts[0];
      var mark = (parts[1].signals || {})[id] || {};
      var chart = parts[2];
      document.title = sig.ticker + " · SIFT Buy Signals";
      mount.textContent = "";
      mount.appendChild(el("h1", {}, sig.ticker + " · " + sig.company));
      var kv = el("div", { class: "bs-kv" });
      [
        ["Original entry", money(sig.paper_entry_price)],
        ["Current price", money(mark.current_price)],
        ["Forward return", pct(mark.forward_return)],
        ["Versus QQQ", pct(mark.vs_qqq)],
        ["Versus Russell 2000", pct(mark.vs_iwm)],
        ["Max gain", pct(mark.max_gain)],
        ["Max drawdown", pct(mark.max_drawdown)],
        ["Opportunity score", String(sig.opportunity_score) + " · " + sig.model_version]
      ].forEach(function (pair) {
        var box = el("div");
        box.appendChild(el("span", {}, pair[0]));
        var b = el("b", { class: pair[0].indexOf("return") >= 0 || pair[0].indexOf("Versus") >= 0 || pair[0].indexOf("Max") >= 0 ? cls(parseFloat(String(pair[1]).replace(/[+%−]/g, function (ch) { return ch === "−" ? "-" : ""; }))) : "" }, pair[1]);
        if (pair[0] === "Forward return") b.className = cls(mark.forward_return);
        if (pair[0] === "Versus QQQ") b.className = cls(mark.vs_qqq);
        if (pair[0] === "Versus Russell 2000") b.className = cls(mark.vs_iwm);
        if (pair[0] === "Max gain") b.className = cls(mark.max_gain);
        if (pair[0] === "Max drawdown") b.className = cls(mark.max_drawdown);
        box.appendChild(b);
        kv.appendChild(box);
      });
      mount.appendChild(kv);
      var canvas = el("canvas", { class: "bs-chart", id: "bs-price-chart" });
      mount.appendChild(canvas);
      drawChart(canvas, chart);
      mount.appendChild(el("p", { class: "bs-note" }, "The gold line marks the original paper entry. Original entry price is never rewritten."));

      function block(title, text) {
        var sec = el("section", { class: "bs-section" });
        sec.appendChild(el("h2", {}, title));
        sec.appendChild(el("p", {}, text || "Unavailable"));
        mount.appendChild(sec);
      }
      block("Original investment thesis", sig.thesis || sig.reason);
      var fin = sig.features_at_signal || {};
      block("Financial information at signal", "Price " + money(fin.price) + " · market cap " + cap(fin.market_cap) + " · revenue growth " + pct(fin.revenue_growth) + " · runway months " + (fin.runway_months == null ? "—" : Number(fin.runway_months).toFixed(1)));
      var risks = el("section", { class: "bs-section" });
      risks.appendChild(el("h2", {}, "Current risks"));
      var ul = el("ul");
      (sig.risks || []).forEach(function (item) { ul.appendChild(el("li", {}, item)); });
      risks.appendChild(ul);
      mount.appendChild(risks);
      block("Historical opportunity score", "Original score " + sig.original_opportunity_score + " from model " + sig.model_version + ". Later model versions do not rewrite this record.");
      var src = el("section", { class: "bs-section" });
      src.appendChild(el("h2", {}, "Original source links"));
      var sul = el("ul");
      (sig.sources || []).forEach(function (item) {
        var li = el("li");
        if (item.url && /^https:\/\//.test(item.url)) {
          var a = el("a", { href: item.url, rel: "noopener noreferrer", target: "_blank" }, item.label || item.url);
          li.appendChild(a);
        } else {
          li.textContent = item.label || "Source unavailable";
        }
        sul.appendChild(li);
      });
      src.appendChild(sul);
      mount.appendChild(src);
    }).catch(function () {
      mount.appendChild(el("p", { class: "bs-empty" }, "This signal record is unavailable."));
    });
  }

  function renderResearch() {
    var perf = document.getElementById("bs-performance");
    var back = document.getElementById("bs-backtest");
    var watch = document.getElementById("bs-watchlist");
    if (perf) {
      load("data/buy_signals/portfolio.json").then(function (p) {
        var r = p.restricted || {};
        var b = p.buy_and_hold || {};
        perf.textContent = "";
        var kv = el("div", { class: "bs-kv" });
        [
          ["Paper portfolio", money(r.equity)],
          ["Total return", pct(r.total_return)],
          ["Max drawdown", pct(r.max_drawdown)],
          ["Win rate", b.win_rate == null ? "—" : (b.win_rate * 100).toFixed(1) + "%"],
          ["Average stock return", pct(b.average_return)],
          ["Best", b.best ? b.best.ticker + " " + pct(b.best.forward_return) : "—"],
          ["Worst", b.worst ? b.worst.ticker + " " + pct(b.worst.forward_return) : "—"],
          ["2x / 5x / 10x", ((b.multiples || {})["2x"] || 0) + " / " + ((b.multiples || {})["5x"] || 0) + " / " + ((b.multiples || {})["10x"] || 0)]
        ].forEach(function (pair) {
          var box = el("div");
          box.appendChild(el("span", {}, pair[0]));
          box.appendChild(el("b", {}, pair[1]));
          kv.appendChild(box);
        });
        perf.appendChild(kv);
        perf.appendChild(el("p", { class: "bs-note" }, r.note || p.policy && p.policy.rule || ""));
        perf.appendChild(el("p", { class: "bs-note" }, "Buy-and-hold marks stay with every original signal even if the restricted paper book later exits. The book is never reset to hide losses."));
      }).catch(function () {
        perf.appendChild(el("p", { class: "bs-note" }, "Portfolio figures unavailable."));
      });
    }
    if (watch) {
      load("data/buy_signals/watchlist.json").then(function (w) {
        watch.textContent = "";
        if (!(w.items || []).length) {
          watch.appendChild(el("p", { class: "bs-empty" }, "No watchlist names in the latest screen."));
          return;
        }
        (w.items || []).slice(0, 20).forEach(function (item) {
          var row = el("div", { class: "bs-row" });
          row.appendChild(el("div", { class: "bs-ticker" }, item.ticker));
          var mid = el("div");
          mid.appendChild(el("div", {}, item.company || ""));
          mid.appendChild(el("div", { class: "bs-meta" }, (item.classification || "") + " · " + money(item.price) + " · " + cap(item.market_cap)));
          row.appendChild(mid);
          row.appendChild(el("div", { class: "bs-num" }, String(item.score)));
          watch.appendChild(row);
        });
      }).catch(function () {
        watch.appendChild(el("p", { class: "bs-note" }, "Watchlist unavailable."));
      });
    }
    if (back) {
      load("data/buy_signals/backtest.json").then(function (bt) {
        back.textContent = "";
        back.appendChild(el("p", { class: "bs-note" }, bt.label + ". " + (bt.evaluation || "")));
        back.appendChild(el("p", { class: "bs-note" }, bt.survivorship_note || ""));
        var table = el("table", { class: "bs-table" });
        var thead = el("thead");
        var hr = el("tr");
        ["Rule", "Period", "Horizon", "Sample", "Win rate", "Avg return", "Median", "Max DD", "Vs QQQ"].forEach(function (h) {
          hr.appendChild(el("th", { class: h === "Rule" || h === "Period" || h === "Horizon" ? "" : "num" }, h));
        });
        thead.appendChild(hr);
        table.appendChild(thead);
        var tb = el("tbody");
        var results = bt.results || {};
        Object.keys(results).forEach(function (rule) {
          ["out_of_sample", "in_sample"].forEach(function (period) {
            var horizons = results[rule][period] || {};
            ["1y", "3y", "5y"].forEach(function (hz) {
              var row = horizons[hz] || {};
              var tr = el("tr");
              tr.appendChild(el("td", {}, rule));
              tr.appendChild(el("td", {}, period.replace("_", " ")));
              tr.appendChild(el("td", {}, hz));
              tr.appendChild(el("td", { class: "num" }, String(row.complete ?? 0)));
              tr.appendChild(el("td", { class: "num" }, row.win_rate == null ? "—" : (row.win_rate * 100).toFixed(1) + "%"));
              tr.appendChild(el("td", { class: "num " + cls(row.average_return) }, pct(row.average_return)));
              tr.appendChild(el("td", { class: "num " + cls(row.median_return) }, pct(row.median_return)));
              tr.appendChild(el("td", { class: "num " + cls(row.max_drawdown) }, pct(row.max_drawdown)));
              tr.appendChild(el("td", { class: "num " + cls(row.average_vs_qqq) }, pct(row.average_vs_qqq)));
              tb.appendChild(tr);
            });
          });
        });
        table.appendChild(tb);
        var wrap = el("div", { class: "bs-table-wrap" });
        wrap.appendChild(table);
        back.appendChild(wrap);
        var more = el("details");
        more.appendChild(el("summary", {}, "All horizons and unavailable tickers"));
        more.appendChild(el("pre", {}, JSON.stringify({
          unavailable: (bt.study_universe || {}).unavailable || [],
          untested_live_fields: bt.untested_live_fields || [],
          full: Object.fromEntries(Object.keys(results).map(function (rule) { return [rule, results[rule].full]; }))
        }, null, 2)));
        back.appendChild(more);
      }).catch(function () {
        back.appendChild(el("p", { class: "bs-note" }, "Backtest results unavailable."));
      });
    }
  }

  var sort = document.getElementById("bs-sort");
  if (sort) sort.addEventListener("change", renderList);
  renderList();
  renderDetail();
  renderResearch();
})();
