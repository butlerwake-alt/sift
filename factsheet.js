/* Shared professional strategy factsheet. Paper only. No invented chart data. */
(function (global) {
  "use strict";

  var FAMILIES = ["Stock Strategy", "Bot Strategy", "Memecoin Bot Strategy"];
  var STOCK_DESK = { 8: 1, 9: 1, 10: 1, 11: 1, 12: 1, 14: 1, 17: 1, 18: 1, 19: 1, 20: 1, 21: 1 };
  var STOCK_RESEARCH = {
    faber_10m_sma: 1,
    ibs_reversion: 1,
    rsi2_connors: 1,
    gem_dual_momentum: 1,
    turn_of_month: 1
  };
  var CHART_CDN = "https://unpkg.com/lightweight-charts@4.2.1/dist/lightweight-charts.standalone.production.js";
  var DISPLAY_CAP = 800;
  var libPromise = null;

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function displayName(s) {
    return (s && (s.display_name || s.name)) || "";
  }

  function strategyId(s) {
    if (!s) return "";
    if (s.id != null) return String(s.id);
    if (s.n != null) return String(s.n).padStart(2, "0");
    if (s.key) return String(s.key);
    return "";
  }

  function familyOf(s) {
    if (!s) return "Bot Strategy";
    if (FAMILIES.indexOf(s.family) >= 0) return s.family;
    var id = strategyId(s);
    if (id.indexOf("M-NEW") === 0 || id === "memescan-v2") return "Memecoin Bot Strategy";
    if (id.indexOf("S-NEW") === 0) return "Stock Strategy";
    if (s.n != null && STOCK_DESK[s.n]) return "Stock Strategy";
    if (s.key && STOCK_RESEARCH[s.key]) return "Stock Strategy";
    if (s.category === "Stock Strategy") return "Stock Strategy";
    return "Bot Strategy";
  }

  function familyClass(family) {
    if (family === "Stock Strategy") return "family-stock";
    if (family === "Memecoin Bot Strategy") return "family-meme";
    return "family-bot";
  }

  function normalizePoints(points) {
    if (!points || !points.length) return [];
    return points
      .map(function (p) {
        if (Array.isArray(p)) return { date: p[0], equity: Number(p[1]) };
        return { date: p.date, equity: Number(p.equity) };
      })
      .filter(function (p) {
        return p.date && Number.isFinite(p.equity);
      });
  }

  function downsample(points, cap) {
    cap = cap || DISPLAY_CAP;
    if (!points || points.length <= cap) return points || [];
    var out = [];
    var step = (points.length - 1) / (cap - 1);
    for (var i = 0; i < cap; i++) {
      out.push(points[Math.round(i * step)]);
    }
    if (out[out.length - 1] !== points[points.length - 1]) out[out.length - 1] = points[points.length - 1];
    return out;
  }

  function daySpan(points) {
    if (!points || points.length < 2) return 0;
    var a = Date.parse(points[0].date + "T00:00:00Z");
    var b = Date.parse(points[points.length - 1].date + "T00:00:00Z");
    if (!Number.isFinite(a) || !Number.isFinite(b)) return 0;
    return Math.max(0, Math.round((b - a) / 86400000));
  }

  function maxDrawdown(points) {
    var vals = (points || []).map(function (p) { return p.equity; }).filter(Number.isFinite);
    if (!vals.length) return null;
    var peak = vals[0];
    var worst = 0;
    for (var i = 0; i < vals.length; i++) {
      peak = Math.max(peak, vals[i]);
      worst = Math.min(worst, vals[i] / peak - 1);
    }
    return worst;
  }

  function totalReturn(points) {
    if (!points || points.length < 2) return null;
    var a = points[0].equity;
    var b = points[points.length - 1].equity;
    if (!(a > 0) || !Number.isFinite(b)) return null;
    return b / a - 1;
  }

  function cagrFromPoints(points) {
    if (!points || points.length < 2) return null;
    var days = daySpan(points);
    if (days < 30) return null;
    var tr = totalReturn(points);
    if (tr == null || !(points[0].equity > 0)) return null;
    var years = days / 365.25;
    if (years <= 0) return null;
    return Math.pow(1 + tr, 1 / years) - 1;
  }

  function sharpeFromDaily(points) {
    var vals = (points || []).map(function (p) { return p.equity; }).filter(Number.isFinite);
    if (vals.length < 6) return null;
    var rets = [];
    for (var i = 1; i < vals.length; i++) rets.push(vals[i] / vals[i - 1] - 1);
    var mean = rets.reduce(function (a, b) { return a + b; }, 0) / rets.length;
    var varr = rets.reduce(function (a, b) { return a + (b - mean) * (b - mean); }, 0) / (rets.length - 1);
    var sd = Math.sqrt(varr);
    if (!sd) return null;
    return (mean / sd) * Math.sqrt(252);
  }

  function sortinoFromDaily(points) {
    var vals = (points || []).map(function (p) { return p.equity; }).filter(Number.isFinite);
    if (vals.length < 6) return null;
    var rets = [];
    for (var i = 1; i < vals.length; i++) rets.push(vals[i] / vals[i - 1] - 1);
    var mean = rets.reduce(function (a, b) { return a + b; }, 0) / rets.length;
    var downside = rets.filter(function (r) { return r < 0; });
    if (!downside.length) return mean > 0 ? Infinity : null;
    var dvar = downside.reduce(function (a, b) { return a + b * b; }, 0) / downside.length;
    var dsd = Math.sqrt(dvar);
    if (!dsd) return null;
    return (mean / dsd) * Math.sqrt(252);
  }

  function underwater(points) {
    var out = [];
    var peak = null;
    (points || []).forEach(function (p) {
      if (!Number.isFinite(p.equity)) return;
      peak = peak == null ? p.equity : Math.max(peak, p.equity);
      out.push({ date: p.date, equity: peak > 0 ? p.equity / peak - 1 : 0 });
    });
    return out;
  }

  function monthlyReturns(points) {
    if (!points || points.length < 2) return [];
    var byMonth = {};
    points.forEach(function (p) {
      var m = String(p.date).slice(0, 7);
      byMonth[m] = p.equity;
    });
    var months = Object.keys(byMonth).sort();
    var out = [];
    for (var i = 1; i < months.length; i++) {
      var prev = byMonth[months[i - 1]];
      var cur = byMonth[months[i]];
      if (prev > 0 && Number.isFinite(cur)) {
        out.push({ month: months[i], ret: cur / prev - 1 });
      }
    }
    return out;
  }

  function rolling12m(points) {
    if (!points || points.length < 2) return [];
    var out = [];
    var j = 0;
    for (var i = 0; i < points.length; i++) {
      var t = Date.parse(points[i].date + "T00:00:00Z");
      while (j < i && Date.parse(points[j].date + "T00:00:00Z") <= t - 365.25 * 86400000) j++;
      var base = points[j];
      if (!base || !(base.equity > 0)) continue;
      var days = (t - Date.parse(base.date + "T00:00:00Z")) / 86400000;
      if (days < 300) continue;
      out.push({ date: points[i].date, equity: points[i].equity / base.equity - 1 });
    }
    return out;
  }

  function pct(v, digits) {
    digits = digits == null ? 2 : digits;
    if (v == null || !Number.isFinite(v) || v === Infinity) return "—";
    var sign = v > 0 ? "+" : v < 0 ? "−" : "";
    return sign + (Math.abs(v) * 100).toFixed(digits) + "%";
  }

  function num(v, digits) {
    digits = digits == null ? 2 : digits;
    if (v == null || !Number.isFinite(v) || v === Infinity) return "—";
    return (v < 0 ? "−" : "") + Math.abs(v).toFixed(digits);
  }

  function money(v) {
    if (v == null || !Number.isFinite(v)) return "—";
    return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function toneClass(v) {
    if (v == null || !Number.isFinite(v)) return "";
    if (v > 0.0005) return "tone-up";
    if (v < -0.0005) return "tone-down";
    return "";
  }

  function whyText(s) {
    if (!s) return "";
    if (typeof s.why === "string") return s.why;
    if (s.why && s.why.text) return s.why.text;
    return "";
  }

  function failText(s) {
    if (!s) return "";
    return s.why_fail || s.risk || s.interpretation || "";
  }

  function isStale(s) {
    if (!s) return false;
    if (s.stale === true) return true;
    if (/^stale$/i.test(String(s.tag || ""))) return true;
    if (/stale/i.test(String(s.status || ""))) return true;
    if (/stale/i.test(String(s.asOfLabel || ""))) return true;
    return false;
  }

  function statusLabel(s, kind) {
    if (!s) return "Forward paper";
    // Stale is never the status chip — callers add a separate "Stale data" badge.
    if (s.viral_claim_check || s.badge === "Viral-claim check") return "Viral-claim check";
    if (s.viral_prompt_check || s.badge === "Viral-prompt check") return s.badge || "Viral-claim check";
    if (s.planned) return "Planned";
    if (kind === "research" || s.statusKind === "historical") return "Historical backtest";
    if (s.experiment_label) {
      if (/viral/i.test(s.experiment_label)) return s.badge || (s.viral_claim_check ? "Viral-claim check" : "New experiment");
      return "New experiment";
    }
    if (s.label && /planned/i.test(String(s.tag || ""))) return "Planned";
    if (s.tag && /planned/i.test(s.tag)) return "Planned";
    var tag = s.tag;
    if (tag && !/^stale$/i.test(String(tag)) && !/stale/i.test(String(tag))) return String(tag).replace(/Proven in backtest/gi, "Historical Backtest");
    if (s.status && !/stale/i.test(String(s.status))) return /^live$/i.test(String(s.status).trim()) ? "Forward paper" : s.status;
    return "Forward paper";
  }

  function staleChip(model) {
    if (!model || !model.stale) return "";
    return '<span class="fs-status fs-stale" data-stale-chip="1">Stale data</span>';
  }

  /**
   * Presentation-only drawdown labels.
   * Never infer a halt from a breach alone — only from recorded status / halted flag.
   * Forward and historical breaches are judged from their own max-drawdown fields
   * (and nested backtest.over_10pct_dd). Top-level over_10pct_dd may OR historical
   * into forward for viral trackers; do not treat that alone as a forward breach.
   */
  function isHaltedStatus(status, explicitHalted) {
    if (explicitHalted === true) return true;
    var s = String(status || "");
    return /\bhalt/i.test(s);
  }

  function drawdownState(opts) {
    opts = opts || {};
    var fwdDd = opts.forwardMaxDd;
    var btDd = opts.backtestMaxDd;
    if (fwdDd == null && opts.max_drawdown != null) fwdDd = opts.max_drawdown;
    if (btDd == null && opts.backtest && opts.backtest.max_drawdown != null) {
      btDd = opts.backtest.max_drawdown;
    }
    var fwdBreach = fwdDd != null && Number.isFinite(fwdDd) && fwdDd < -0.10;
    var btFlag = opts.backtest && opts.backtest.over_10pct_dd;
    var btBreach = (btDd != null && Number.isFinite(btDd) && btDd < -0.10) || !!btFlag;
    var halted = isHaltedStatus(opts.status, opts.halted);
    var labels = [];
    if (halted) {
      labels.push("Halted · in cash");
    } else if (fwdBreach) {
      labels.push("Forward limit breached · still tracking");
    }
    if (btBreach && !fwdBreach && !halted) {
      labels.push("Historical breach only");
    } else if (btBreach && (fwdBreach || halted)) {
      labels.push("Historical breach");
    }
    return {
      forwardMaxDd: fwdDd,
      backtestMaxDd: btDd,
      forwardBreach: fwdBreach,
      historicalBreach: btBreach,
      halted: halted,
      labels: labels,
      hasAny: labels.length > 0 || fwdBreach || btBreach || halted
    };
  }

  function ddBadge(model) {
    var state = drawdownState({
      forwardMaxDd: model.forwardMaxDd,
      backtestMaxDd: model.backtestMaxDd,
      max_drawdown: model.max_drawdown,
      backtest: model.backtest,
      status: model.status,
      halted: model.halted
    });
    if (!state.hasAny && !model.over_10pct_dd) return "";
    if (!state.labels.length && model.over_10pct_dd) {
      // Combined flag without a measurable forward breach → treat as historical warning.
      state.labels.push("Historical breach only");
      state.historicalBreach = true;
    }
    return state.labels.map(function (label) {
      var cls = "fs-dd";
      if (/Historical/i.test(label)) cls += " fs-dd-hist";
      if (/Halted/i.test(label)) cls += " fs-dd-halt";
      if (/Forward limit/i.test(label)) cls += " fs-dd-fwd";
      return '<span class="' + cls + '">' + esc(label) + "</span>";
    }).join(" ");
  }

  function ddBadgeFromStrategy(s) {
    if (!s) return "";
    var bt = s.backtest || {};
    var state = drawdownState({
      forwardMaxDd: s.max_drawdown,
      backtestMaxDd: bt.max_drawdown,
      backtest: bt,
      status: s.status,
      halted: s.halted
    });
    if (!state.labels.length && s.over_10pct_dd && !state.forwardBreach) {
      state.labels.push("Historical breach only");
      state.historicalBreach = true;
    }
    if (!state.labels.length) return "";
    return state.labels.map(function (label) {
      var cls = "dd-breach";
      if (/Historical/i.test(label)) cls += " dd-hist";
      if (/Halted/i.test(label)) cls += " dd-halt";
      if (/Forward limit/i.test(label)) cls += " dd-fwd";
      return '<span class="' + cls + '">' + esc(label) + "</span>";
    }).join(" ");
  }

  function historicalDdWarning(s) {
    if (!s) return "";
    var bt = s.backtest || {};
    var btDd = bt.max_drawdown;
    var hist = (btDd != null && Number.isFinite(btDd) && btDd < -0.10) || !!bt.over_10pct_dd;
    if (!hist) return "";
    var pctText = "Not reported";
    if (btDd != null && Number.isFinite(btDd)) {
      pctText = (btDd < 0 ? "−" : "") + (Math.abs(btDd) * 100).toFixed(2) + "%";
    }
    return '<p class="dd-hist-note" role="note"><span class="dd-breach dd-hist">Historical breach only</span> Historical backtest max drawdown ' +
      esc(pctText) + ". Separate from forward max drawdown.</p>";
  }

  function ensureChartsLib() {
    if (global.LightweightCharts) return Promise.resolve(global.LightweightCharts);
    if (libPromise) return libPromise;
    libPromise = new Promise(function (resolve) {
      var existing = document.querySelector('script[data-sift-lwc]');
      if (existing) {
        existing.addEventListener("load", function () { resolve(global.LightweightCharts || null); });
        existing.addEventListener("error", function () { resolve(null); });
        return;
      }
      var s = document.createElement("script");
      s.src = CHART_CDN;
      s.async = true;
      s.dataset.siftLwc = "1";
      s.onload = function () { resolve(global.LightweightCharts || null); };
      s.onerror = function () { resolve(null); };
      document.head.appendChild(s);
    });
    return libPromise;
  }

  function toChartData(points, asPct) {
    return (points || []).map(function (p) {
      return {
        time: String(p.date).slice(0, 10),
        value: asPct ? p.equity * 100 : p.equity
      };
    }).filter(function (p) {
      return /^\d{4}-\d{2}-\d{2}$/.test(p.time) && Number.isFinite(p.value);
    });
  }

  function themeColors() {
    var dark = document.documentElement.getAttribute("data-theme") !== "light";
    return {
      bg: dark ? "#0c131d" : "#ffffff",
      text: dark ? "#93a4ba" : "#52647a",
      grid: dark ? "#2a384c" : "#d5deea",
      line: dark ? "#5eb0ff" : "#1d4e9e",
      bench: dark ? "#8a9bb0" : "#6a7d94",
      up: dark ? "#3dce86" : "#067647",
      down: dark ? "#ff6b7a" : "#c0162c",
      dash: dark ? "#e6b325" : "#8a5a00"
    };
  }

  function mountLineChart(host, seriesList, opts) {
    opts = opts || {};
    host.innerHTML = "";
    return ensureChartsLib().then(function (LC) {
      if (!LC) {
        host.innerHTML = '<div class="fs-placeholder"><strong>Chart library unavailable</strong>Reload with network access to draw charts.</div>';
        return null;
      }
      var colors = themeColors();
      var chart = LC.createChart(host, {
        width: host.clientWidth || 640,
        height: host.clientHeight || 260,
        layout: {
          background: { color: colors.bg },
          textColor: colors.text,
          fontFamily: "IBM Plex Mono, ui-monospace, monospace"
        },
        grid: {
          vertLines: { color: colors.grid },
          horzLines: { color: colors.grid }
        },
        rightPriceScale: {
          borderVisible: false,
          autoScale: true,
          mode: opts.log ? 1 : 0
        },
        timeScale: { borderVisible: false, fixLeftEdge: true, fixRightEdge: true },
        localization: {
          priceFormatter: opts.pct
            ? function (v) { return (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(1) + "%"; }
            : function (v) { return "$" + Math.round(v).toLocaleString("en-US"); }
        }
      });
      seriesList.forEach(function (item) {
        var data = toChartData(item.points, opts.pct);
        if (data.length < 2) return;
        var series;
        if (item.area) {
          series = chart.addAreaSeries({
            lineColor: item.color || colors.line,
            topColor: "transparent",
            bottomColor: "transparent",
            lineWidth: 2,
            priceLineVisible: false,
            lastValueVisible: true,
            crosshairMarkerVisible: false
          });
        } else {
          series = chart.addLineSeries({
            color: item.color || colors.line,
            lineWidth: item.width || 2,
            lineStyle: item.dashed ? 2 : 0,
            priceLineVisible: false,
            lastValueVisible: !item.dashed,
            crosshairMarkerVisible: false
          });
        }
        series.setData(data);
        if (item.priceLines) {
          item.priceLines.forEach(function (pl) {
            series.createPriceLine({
              price: pl.price,
              color: pl.color || colors.dash,
              lineWidth: 1,
              lineStyle: 2,
              axisLabelVisible: true,
              title: pl.title || ""
            });
          });
        }
      });
      chart.timeScale().fitContent();
      var ro = typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(function () {
          chart.applyOptions({ width: host.clientWidth, height: host.clientHeight });
        })
        : null;
      if (ro) ro.observe(host);
      return { chart: chart, setLog: function (log) {
        chart.priceScale("right").applyOptions({ mode: log ? 1 : 0 });
      } };
    });
  }

  function heatmapSvg(monthly) {
    if (!monthly.length) return "";
    var years = {};
    monthly.forEach(function (m) {
      var y = m.month.slice(0, 4);
      var mo = Number(m.month.slice(5, 7));
      years[y] = years[y] || {};
      years[y][mo] = m.ret;
    });
    var yearKeys = Object.keys(years).sort();
    var cell = 18;
    var labelW = 36;
    var w = labelW + 12 * cell + 8;
    var h = 18 + yearKeys.length * cell + 8;
    var months = ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"];
    var html = '<svg viewBox="0 0 ' + w + " " + h + '" role="img" aria-label="Monthly returns heatmap">';
    months.forEach(function (lab, i) {
      html += '<text x="' + (labelW + i * cell + cell / 2) + '" y="12" text-anchor="middle" font-size="9" fill="currentColor">' + lab + "</text>";
    });
    yearKeys.forEach(function (y, yi) {
      html += '<text x="2" y="' + (22 + yi * cell + cell * 0.7) + '" font-size="9" fill="currentColor">' + y + "</text>";
      for (var mo = 1; mo <= 12; mo++) {
        var r = years[y][mo];
        var fill = "#2a384c";
        if (r != null) {
          var intensity = Math.min(1, Math.abs(r) / 0.08);
          if (r >= 0) fill = "rgba(61, 206, 134," + (0.2 + intensity * 0.8) + ")";
          else fill = "rgba(255, 107, 122," + (0.2 + intensity * 0.8) + ")";
        }
        html += '<rect x="' + (labelW + (mo - 1) * cell) + '" y="' + (18 + yi * cell) + '" width="' + (cell - 2) + '" height="' + (cell - 2) + '" rx="2" fill="' + fill + '"/>';
      }
    });
    html += "</svg>";
    return '<div class="fs-heatmap">' + html + "</div>";
  }

  function placeholder(title, detail) {
    var t = title || "Chart coming";
    var d = detail || "";
    if (d && d === t) d = "";
    return (
      '<div class="fs-placeholder" data-placeholder="1"><strong>' +
      esc(t) +
      "</strong>" +
      (d ? esc(d) : "") +
      "</div>"
    );
  }

  function publishedCaption(path, asOf) {
    return (
      '<p class="fs-caption">Published from existing backtest files' +
      (path ? " · <code>" + esc(path) + "</code>" : "") +
      (asOf ? " · as of " + esc(asOf) : "") +
      ". Not original evidence.</p>"
    );
  }

  function statsRows(model) {
    var st = model.stats || {};
    var methodNote = st.methodNote || "";
    var rows = [
      ["CAGR", pct(st.cagr), toneClass(st.cagr)],
      ["Max drawdown", pct(st.maxDd), toneClass(st.maxDd)],
      ["Sharpe", num(st.sharpe), ""],
      ["Sortino", st.sortino == null ? "—" : (st.sortino === Infinity ? "∞" : num(st.sortino)), ""],
      ["Win rate", st.winRate == null ? "—" : pct(st.winRate, 1), ""],
      ["Trades", st.trades == null ? "—" : String(st.trades), ""],
      ["Exposure", st.exposure == null ? "—" : pct(st.exposure, 1), ""],
      ["Full sample", st.fullLabel || "—", ""],
      ["Out-of-sample / holdout", st.oosLabel || "—", ""],
      ["Vs benchmark", st.vsBench == null ? "—" : pct(st.vsBench), toneClass(st.vsBench)]
    ];
    var html = '<table class="fs-stats"><tbody>';
    rows.forEach(function (r) {
      html += "<tr><th>" + esc(r[0]) + '</th><td class="' + r[2] + '">' + esc(r[1]) + "</td></tr>";
    });
    html += "</tbody></table>";
    if (methodNote) html += '<p class="fs-caption">' + esc(methodNote) + "</p>";
    return html;
  }

  function fillLogHtml(fills) {
    if (!fills || !fills.length) {
      return '<p class="meta">Fill log not published for this strategy.</p>';
    }
    var body = fills.slice().reverse().map(function (f) {
      var when = f.timestamp || f.date || "";
      if (when && global.prettyEtStamp) when = global.prettyEtStamp(when);
      return (
        "<tr><td>" + esc(when) +
        "</td><td>" + esc(f.side) +
        "</td><td>" + esc(f.symbol || "") +
        '</td><td class="num-col">' + esc(f.price) +
        '</td><td class="num-col">' + esc(f.qty || f.shares || f.units || "") +
        '</td><td class="num-col">' + esc(f.fees || f.fee || "") +
        "</td><td>" + esc(f.reason || "") + "</td></tr>"
      );
    }).join("");
    return (
      '<div class="fs-fills"><table><thead><tr><th>When</th><th>Side</th><th>Symbol</th><th>Price</th><th>Qty</th><th>Fees</th><th>Reason</th></tr></thead><tbody>' +
      body +
      "</tbody></table></div>"
    );
  }

  function buildStatsFromSeries(points, stored, opts) {
    opts = opts || {};
    stored = stored || {};
    var cagr = stored.cagr != null ? stored.cagr : cagrFromPoints(points);
    var maxDd = stored.max_drawdown != null ? stored.max_drawdown : maxDrawdown(points);
    var sharpe = stored.sharpe != null ? stored.sharpe : sharpeFromDaily(points);
    var sortino = stored.sortino != null ? stored.sortino : (opts.daily ? sortinoFromDaily(points) : null);
    var notes = [];
    if (stored.cagr == null && cagr != null) notes.push("CAGR computed from published series");
    if (stored.sharpe == null && sharpe != null) notes.push("Sharpe from daily published series");
    if (sortino != null && stored.sortino == null) notes.push("Sortino from daily published series");
    if (sortino == null) notes.push("Sortino unavailable without a daily series");
    return {
      cagr: cagr,
      maxDd: maxDd,
      sharpe: sharpe,
      sortino: sortino,
      winRate: stored.win_rate != null ? stored.win_rate : stored.winRate,
      trades: stored.trades != null ? stored.trades : stored.fill_count,
      exposure: stored.exposure != null ? stored.exposure : stored.time_in_market,
      fullLabel: opts.fullLabel || (stored.start && stored.end ? stored.start + " → " + stored.end : "—"),
      oosLabel: opts.oosLabel || (
        stored.holdout_start && stored.holdout_end
          ? stored.holdout_start + " → " + stored.holdout_end
          : (stored.out_of_sample && stored.out_of_sample.start
            ? stored.out_of_sample.start + " → " + stored.out_of_sample.end
            : "—")
      ),
      vsBench: stored.benchmark_gap != null ? stored.benchmark_gap : opts.vsBench,
      methodNote: notes.length ? "Method: " + notes.join("; ") + "." : (opts.methodNote || "")
    };
  }

  function labUI() { return global.SiftLabUI || null; }

  /* Header badges show forward and halt states only; a historical breach is labeled in the backtest view. */
  function forwardBadges(model) {
    var state = drawdownState({ forwardMaxDd: model.forwardMaxDd, backtestMaxDd: model.backtestMaxDd, max_drawdown: model.max_drawdown, backtest: model.backtest, status: model.status, halted: model.halted });
    var out = "";
    if (state.halted) out += '<span class="fs-dd fs-dd-halt">Halted · in cash</span>';
    else if (state.forwardBreach) out += '<span class="fs-dd fs-dd-fwd">⚠ Forward limit breached · still tracking</span>';
    return out;
  }
  function historicalBadges(model) {
    var state = drawdownState({ forwardMaxDd: model.forwardMaxDd, backtestMaxDd: model.backtestMaxDd, max_drawdown: model.max_drawdown, backtest: model.backtest, status: model.status, halted: model.halted });
    var hist = state.historicalBreach || (!!model.over_10pct_dd && !state.forwardBreach && !state.halted && model.backtestMaxDd != null && model.backtestMaxDd < -0.10);
    if (!hist) return "";
    return '<span class="fs-dd fs-dd-hist">' + (state.forwardBreach || state.halted ? "Historical breach" : "Historical breach only") + "</span>";
  }

  function tabList(model) {
    var lab = model.lab;
    var tabs = [];
    if (model.replayHtml != null) tabs.push({ key: "replay", label: "Candle replay" });
    else tabs.push({ key: "forward", label: "Forward paper" });
    if (!model.noTradeLog) tabs.push({ key: "trades", label: "Trade log" });
    tabs.push({ key: "backtest", label: "Historical backtest" });
    tabs.push({ key: "rules", label: "Rules" });
    tabs.push({ key: "methodology", label: "Methodology" });
    return tabs;
  }

  function backtestAssumptions(model) {
    var bt = model.backtest || {};
    var rows = [
      ["Data source", model.dataSource || "—"],
      ["Costs", model.costs || "—"],
      ["Window", model.stats && model.stats.fullLabel ? model.stats.fullLabel : "—"]
    ];
    if (model.stats && model.stats.oosLabel && model.stats.oosLabel !== "—") rows.push(["Out-of-sample / holdout", model.stats.oosLabel]);
    if (bt.doubled_cost_total_return != null) rows.push(["Doubled-cost total return", pct(bt.doubled_cost_total_return)]);
    if (bt.doubled_cost_max_drawdown != null) rows.push(["Doubled-cost max drawdown", pct(bt.doubled_cost_max_drawdown)]);
    return '<dl class="fs-meta-grid">' + rows.map(function (r) { return "<div><dt>" + esc(r[0]) + "</dt><dd>" + esc(r[1]) + "</dd></div>"; }).join("") + "</dl>";
  }

  function panelHtml(model, key) {
    var UI = labUI();
    var lab = model.lab;
    if (key === "replay") return model.replayHtml;
    if (key === "forward") {
      if (UI && lab) return UI.forwardPanelHtml(lab, { notes: model.forwardNotes || "" });
      return (
        '<div class="fs-panel" data-panel="forward"><div class="fs-panel-head"><h3>Forward ledger</h3><div class="fs-scale-toggle" data-scale="forward"><button type="button" data-mode="linear" aria-pressed="true">Linear</button><button type="button" data-mode="log" aria-pressed="false">Log</button></div></div><div class="fs-chart-host" data-chart="forward-equity"></div><div class="fs-chart-host fs-chart-sm" data-chart="forward-dd"></div><div data-chart="forward-heat"></div><div class="fs-chart-host fs-chart-sm" data-chart="forward-roll"></div><div data-forward-captions></div></div>' +
        (model.forwardHtml || "")
      );
    }
    if (key === "trades") {
      if (model.tradeHtml != null) return model.tradeHtml;
      if (UI && lab) return UI.tradeLogHtml(lab, { open: model.openTrade });
      return (model.forwardHtml || "") || '<p class="meta">Fill log not published for this strategy.</p>';
    }
    if (key === "backtest") {
      var hb = historicalBadges(model);
      return '<p class="fs-hist-label"><strong>Historical backtest, not forward results.</strong> ' + hb + "</p>" +
        '<div class="fs-panel" data-panel="backtest"><div class="fs-panel-head"><h3>Backtest equity</h3><div class="fs-scale-toggle" data-scale="backtest"><button type="button" data-mode="linear" aria-pressed="true">Linear</button><button type="button" data-mode="log" aria-pressed="false">Log</button></div></div><div class="fs-chart-host" data-chart="backtest-equity"></div><div class="fs-chart-host fs-chart-sm" data-chart="backtest-dd"></div><div data-chart="backtest-heat"></div><div class="fs-chart-host fs-chart-sm" data-chart="backtest-roll"></div><div data-backtest-captions></div></div>' +
        "<h3>Backtest stats</h3>" + statsRows(model) +
        "<h3>Backtest assumptions</h3>" + backtestAssumptions(model);
    }
    if (key === "methodology") {
      return '<details class="fs-method-panel" open>' +
        "<summary>Why we picked this / research notes</summary>" +
        "<p>" + esc(model.why || "Not reported.") + "</p>" +
        (model.plain ? '<p class="fs-what"><strong>What it does.</strong> ' + esc(model.plain) + "</p>" : "") +
        (model.whyFail ? "<h3>Why this could fail</h3><p>" + esc(model.whyFail) + "</p>" : "") +
        "</details>" +
        "<h3>Data source, costs, last updated</h3>" +
        '<dl class="fs-meta-grid">' +
        "<div><dt>Data source</dt><dd>" + esc(model.dataSource || "—") + "</dd></div>" +
        "<div><dt>Costs</dt><dd>" + esc(model.costs || "—") + "</dd></div>" +
        "<div><dt>Last updated</dt><dd>" + esc((global.prettyEtStamp ? global.prettyEtStamp(model.lastUpdated) : model.lastUpdated) || "—") + "</dd></div>" +
        "</dl><p class=\"meta\">Forward paper results and historical backtests stay on their own tabs. This panel is research notes only.</p>";
    }
    return '<h3>Exact frozen rules</h3><ul class="fs-rules">' + (model.rules || []).map(function (r) { return "<li>" + esc(r) + "</li>"; }).join("") + "</ul>" +
      "<p class=\"meta\">Research notes and “Why we picked this” live under the Methodology tab.</p>";
  }

  function renderShell(model) {
    var family = model.family;
    var id = model.id;
    var lab = model.lab;
    var UI = labUI();
    var tabs = tabList(model);
    var current = model.defaultView || tabs[0].key;
    if (!tabs.some(function (tb) { return tb.key === current; })) current = tabs[0].key;
    var evidence = lab && UI ? UI.stageChip(lab) : "";
    var expChip = lab && lab.experiment && model.status !== "New experiment" ? '<span class="fs-status fs-new">New experiment</span>' : "";
    var hasLead = !!(UI && lab && !model.replayHtml);
    var leadChart = "";
    if (hasLead) {
      var win = lab.notStarted ? "Not started" : ((lab.start ? UI.longDay(lab.start) : "Not reported") + " to " + UI.longDay(lab.lastMarkDay));
      leadChart = '<section class="fs-section fs-lead" data-fs="lead">' +
        '<p class="fs-result-kicker"><strong>Forward paper result</strong> — not a historical backtest.</p>' +
        '<dl class="fs-statgrid fs-lead-metrics">' +
        '<div class="fs-stat"><dt>Forward return</dt><dd>' + UI.valueHtml(lab.ret, UI.pct, { notStarted: lab.notStarted, stale: lab.stale }) + '<span class="lab-unit">% of the $10,000 book</span></dd></div>' +
        '<div class="fs-stat"><dt>Date range</dt><dd>' + esc(win) + '<span class="lab-unit">' + esc(UI.daysText(lab.days)) + (lab.closed && lab.closed.count != null ? " · " + esc(UI.closedText(lab)) : "") + "</span></dd></div>" +
        '<div class="fs-stat"><dt>' + esc(lab.benchName) + '</dt><dd>' + UI.valueHtml(lab.benchRet, UI.pct, { notStarted: lab.notStarted, stale: lab.stale }) + '<span class="lab-unit">same-period benchmark</span></dd></div>' +
        '<div class="fs-stat"><dt>Max drawdown</dt><dd>' + UI.valueHtml(lab.maxDd, UI.pctPlain, { notStarted: lab.notStarted, tone: (typeof lab.maxDd === "number" && isFinite(lab.maxDd) && lab.maxDd < -0.00005) ? "down" : "zero" }) + " " + (UI.breachChips(lab, "forward") || "") + '<span class="lab-unit">10% desk limit</span></dd></div>' +
        "</dl>" +
        '<h2 class="fs-panel-title">Equity chart</h2>' +
        UI.chartBlock(lab, { width: 720, height: 200, interactive: true }) +
        "<h3>Trade log</h3>" + UI.tradeLogHtml(lab, { title: "", open: model.openTrade }) +
        "<h3>Current positions or cash</h3>" + UI.holdingsHtml(lab) +
        (lab.position && lab.position.pending ? '<p><span class="lab-k lab-k-pending">Pending order</span> ' + esc(lab.position.pending) + "</p>" : "") +
        "</section>";
    }
    return (
      '<article class="factsheet" data-factsheet="1" data-strategy-id="' + esc(id) + '"' + (hasLead ? ' data-has-lead="1"' : "") + ">" +
      '<header class="fs-header">' +
      '<div class="fs-title-row"><h1>' + esc(model.displayName) + '</h1><span class="fs-id">' + esc(id) + "</span></div>" +
      '<div class="fs-badges">' +
      '<span class="fs-badge ' + familyClass(family) + '">' + esc(family) + "</span>" +
      '<span class="fs-status" data-status-chip="1">' + esc(model.status) + "</span>" +
      expChip + evidence +
      staleChip(model) +
      forwardBadges(model) +
      "</div></header>" +

      leadChart +

      '<div class="fs-tabs" role="tablist" aria-label="Factsheet views">' +
      tabs.map(function (tb) {
        var label = tb.key === "forward" ? "Forward Test" : (tb.key === "backtest" ? "Historical Backtest" : tb.label);
        return '<button type="button" role="tab" id="fs-tab-' + tb.key + '" aria-controls="fs-panel-' + tb.key + '" data-fs-tab="' + tb.key + '" aria-selected="' + (tb.key === current ? "true" : "false") + '"' + (tb.key === current ? "" : ' tabindex="-1"') + ">" + esc(label) + "</button>";
      }).join("") + "</div>" +
      tabs.map(function (tb) {
        var label = tb.key === "forward" ? "Forward Test" : (tb.key === "backtest" ? "Historical Backtest" : tb.label);
        var body = panelHtml(model, tb.key);
        if (hasLead && tb.key === "forward" && UI && lab) {
          body = '<p class="fs-view-label meta"><strong>Forward Test</strong> — recorded paper marks after the experiment start. Chart, headline metrics, positions and recent fills are summarized above. Full evidence details remain here.</p>' +
            '<p class="fs-evidence"><span class="fs-evidence-label">' + UI.stageChip(lab) + "</span> " + esc(lab.stage.note) + "</p>" +
            UI.factsHtml(lab) +
            (UI.contextLine(lab) ? '<p class="lab-context">' + esc(UI.contextLine(lab)) + "</p>" : "") +
            (model.forwardNotes || "");
        } else if (hasLead && tb.key === "trades") {
          body = '<p class="meta">Recent fills are summarized above. Full trade log:</p>' + body;
        }
        return '<section class="fs-section fs-tabpanel" role="tabpanel" id="fs-panel-' + tb.key + '" aria-labelledby="fs-tab-' + tb.key + '" data-fs="' + tb.key + '" data-fs-panel="' + tb.key + '"' + (tb.key === current ? "" : " hidden") + ">" +
          '<h2 class="fs-panel-title">' + esc(label) + "</h2>" +
          (tb.key === "backtest" ? '<p class="fs-view-label meta"><strong>Historical Backtest</strong> — past simulation only. Never mixed into forward ranks.</p>' : "") +
          body + "</section>";
      }).join("") +
      "</article>"
    );
  }

  function paintSeriesPanel(root, prefix, pack) {
    var equityHost = root.querySelector('[data-chart="' + prefix + '-equity"]');
    var ddHost = root.querySelector('[data-chart="' + prefix + '-dd"]');
    var heatHost = root.querySelector('[data-chart="' + prefix + '-heat"]');
    var rollHost = root.querySelector('[data-chart="' + prefix + '-roll"]');
    var captions = root.querySelector(prefix === "forward" ? "[data-forward-captions]" : "[data-backtest-captions]");
    var colors = themeColors();
    var controllers = {};

    if (pack.placeholder) {
      var ph = placeholder(pack.placeholderTitle || "Chart coming", pack.placeholder);
      equityHost.outerHTML = ph;
      ddHost.outerHTML = "";
      heatHost.innerHTML = "";
      rollHost.outerHTML = "";
      if (captions) captions.innerHTML = pack.caption || "";
      return controllers;
    }

    var full = pack.points || [];
    var display = downsample(full);
    var benchDisplay = downsample(pack.benchmark || []);
    var captionBits = [];
    if (full.length > DISPLAY_CAP) {
      captionBits.push("Display downsampled to ~" + DISPLAY_CAP + " points; stats use the full " + full.length + "-point series.");
    }
    if (pack.published) {
      captions.innerHTML = publishedCaption(pack.sourcePath, pack.asOf) +
        (captionBits.length ? '<p class="fs-caption">' + esc(captionBits.join(" ")) + "</p>" : "");
    } else if (captions) {
      captions.innerHTML = captionBits.length ? '<p class="fs-caption">' + esc(captionBits.join(" ")) + "</p>" : "";
    }

    if (full.length < 2) {
      equityHost.outerHTML = placeholder("Chart coming", pack.shortReason || "Series too short to plot.");
      ddHost.outerHTML = placeholder("Too early", "Need at least two marks for drawdown.");
      heatHost.innerHTML = placeholder("Too early for a monthly heatmap.", "");
      rollHost.outerHTML = placeholder("Too early for a 12-month rolling return.", "");
      return controllers;
    }

    mountLineChart(equityHost, [
      { points: display, color: colors.line, width: 2 },
      benchDisplay.length > 1 ? { points: benchDisplay, color: colors.bench, dashed: true, width: 1.5 } : null
    ].filter(Boolean), { log: false }).then(function (ctl) { controllers.equity = ctl; });

    var uw = underwater(display);
    mountLineChart(ddHost, [{
      points: uw,
      color: colors.down,
      width: 2,
      priceLines: [{ price: -0.10, color: colors.dash, title: "−10%" }]
    }], { pct: true, log: false });

    var days = daySpan(full);
    if (days < 90) {
      heatHost.innerHTML = placeholder("Too early for a monthly heatmap.", "Under 3 months of marks.");
    } else {
      heatHost.innerHTML = heatmapSvg(monthlyReturns(full));
    }

    if (days < 365) {
      rollHost.outerHTML = placeholder("Too early for a 12-month rolling return.", "Under 12 months of marks.");
    } else {
      var roll = rolling12m(full);
      var rollDisp = downsample(roll);
      mountLineChart(rollHost, [{
        points: rollDisp.map(function (p) { return { date: p.date, equity: p.equity }; }),
        color: colors.up,
        width: 2
      }], { pct: true, log: false });
    }

    var toggle = root.querySelector('[data-scale="' + prefix + '"]');
    if (toggle) {
      toggle.addEventListener("click", function (ev) {
        var btn = ev.target.closest("button");
        if (!btn) return;
        toggle.querySelectorAll("button").forEach(function (b) {
          b.setAttribute("aria-pressed", b === btn ? "true" : "false");
        });
        if (controllers.equity && controllers.equity.setLog) {
          controllers.equity.setLog(btn.getAttribute("data-mode") === "log");
        }
      });
    }
    return controllers;
  }

  function render(mount, model) {
    if (!mount || !model) return null;
    mount.innerHTML = renderShell(model);
    var root = mount.querySelector(".factsheet");
    var UI = labUI();
    if (UI && model.lab && UI.bindChartInteractions) {
      var map = {};
      map[model.lab.key] = model.lab;
      UI.bindChartInteractions(root, map);
    }
    var legacyForward = !(UI && model.lab) && model.replayHtml == null;
    var painted = {};
    function paintOnce(key) {
      if (painted[key]) return;
      painted[key] = true;
      if (key === "forward" && legacyForward) paintSeriesPanel(root, "forward", model.forwardCharts || { placeholder: "No forward marks." });
      if (key === "backtest") paintSeriesPanel(root, "backtest", model.backtestCharts || { placeholder: "Chart coming" });
    }
    function activate(key, focus) {
      if (!root.querySelectorAll) { paintOnce(key); return; }
      root.querySelectorAll("[data-fs-tab]").forEach(function (tab) {
        var on = tab.getAttribute("data-fs-tab") === key;
        tab.setAttribute("aria-selected", on ? "true" : "false");
        tab.tabIndex = on ? 0 : -1;
        if (on && focus) tab.focus();
      });
      root.querySelectorAll("[data-fs-panel]").forEach(function (panel) {
        panel.hidden = panel.getAttribute("data-fs-panel") !== key;
      });
      paintOnce(key);
    }
    var tabs = tabList(model);
    var start = model.defaultView || tabs[0].key;
    if (!tabs.some(function (tb) { return tb.key === start; })) start = tabs[0].key;
    paintOnce(start);
    if (root.querySelectorAll) {
      var buttons = Array.prototype.slice.call(root.querySelectorAll("[data-fs-tab]"));
      buttons.forEach(function (btn, i) {
        btn.addEventListener("click", function () { activate(btn.getAttribute("data-fs-tab"), false); });
        btn.addEventListener("keydown", function (e) {
          var next = null;
          if (e.key === "ArrowRight") next = buttons[(i + 1) % buttons.length];
          else if (e.key === "ArrowLeft") next = buttons[(i + buttons.length - 1) % buttons.length];
          else if (e.key === "Home") next = buttons[0];
          else if (e.key === "End") next = buttons[buttons.length - 1];
          if (next) { e.preventDefault(); activate(next.getAttribute("data-fs-tab"), true); }
        });
      });
      var openTrade = model.openTrade && root.querySelector ? root.querySelector("#trade-" + model.openTrade) : null;
      if (openTrade && openTrade.scrollIntoView) {
        global.setTimeout(function () { openTrade.scrollIntoView({ block: "center" }); }, 0);
      }
    }
    root.__activate = activate;
    return root;
  }

  /* Deep links: ?view=forward|trades|backtest|rules|replay and ?trade=<entry id> (both optional). */
  function urlView(allowed) {
    try {
      var v = new URLSearchParams(global.location.search).get("view");
      return v && allowed.indexOf(v) >= 0 ? v : null;
    } catch (e) { return null; }
  }
  function urlTrade() {
    try { return new URLSearchParams(global.location.search).get("trade") || null; } catch (e) { return null; }
  }
  function withDeepLink(model) {
    model.defaultView = urlView(["forward", "trades", "backtest", "rules", "replay"]) || model.defaultView || null;
    model.openTrade = urlTrade();
    return model;
  }

  /* ---------- adapters ---------- */

  function deskLab(strategy) {
    var LAB = global.SiftLab;
    if (!LAB) return null;
    try {
      var sift = typeof SIFT !== "undefined" ? SIFT : global.SIFT;
      if (sift && sift.strategies && sift.strategies.some(function (x) { return x.n === strategy.n; })) {
        var found = LAB.build({ sift: sift }).filter(function (st) { return st.key === "desk-" + strategy.n; })[0];
        if (found) return found;
      }
      return LAB.normalizeDesk(strategy, {});
    } catch (err) { return null; }
  }

  function fromDesk(strategy, backtestRec, meta) {
    meta = meta || {};
    var points = normalizePoints(strategy.points);
    var bench = strategy.benchmark && strategy.benchmark.points
      ? normalizePoints(strategy.benchmark.points)
      : [];
    var planned = !!strategy.planned;
    var fwdDd = maxDrawdown(points);
    var btPoints = [];
    var btBench = [];
    var gapReason = null;
    if (backtestRec) {
      if (backtestRec.hasBacktest === false) {
        gapReason = backtestRec.gapReason || "No backtest curve for these exact rules.";
      } else if (backtestRec.equityFrom2020 && backtestRec.equityFrom2020.points) {
        btPoints = normalizePoints(backtestRec.equityFrom2020.points);
      }
    }
    var btDd = maxDrawdown(btPoints);
    var stored = {};
    if (backtestRec && backtestRec.equityFrom2020) {
      stored.start = backtestRec.equityFrom2020.startDate;
      stored.end = backtestRec.equityFrom2020.endDate;
    }
    var stats = buildStatsFromSeries(btPoints, stored, {
      daily: true,
      vsBench: null,
      methodNote: btPoints.length ? "Stats from published backtest equity in data/backtest_by_year.json." : "No backtest equity series."
    });
    if (btPoints.length && bench.length) {
      /* vs bench computed only when matching window exists on desk forward; leave backtest vs from yearly if absent */
    }
    var daysLive = strategy.start && strategy.asOf
      ? Math.round((Date.parse(strategy.asOf) - Date.parse(strategy.start)) / 86400000)
      : daySpan(points);
    var forwardHtml =
      "<p>Current equity: <b>" + esc(money(strategy.latest)) + "</b> (" + esc(strategy.change || pct(totalReturn(points))) + ")</p>" +
      "<p>Vs benchmark: " + esc(
        strategy.benchmark && strategy.benchmark.points && strategy.benchmark.points.length
          ? (strategy.benchmark.name || "Benchmark")
          : "—"
      ) + "</p>" +
      "<p>Window: " + esc(strategy.window || ((strategy.start || "") + " → " + (strategy.asOf || ""))) + "</p>" +
      (daysLive != null && daysLive < 90 ? '<p class="meta">Too early to tell (under 90 days).</p>' : "") +
      "<p>" + esc(strategy.forward || "") + "</p>" +
      fillLogHtml(null);

    var forwardCharts;
    if (planned) {
      forwardCharts = { placeholder: "Not launched. No marks to plot.", placeholderTitle: "Not launched. No marks to plot." };
    } else if (points.length < 2) {
      forwardCharts = { placeholder: "Series too short to plot.", shortReason: "Need at least two marks.", points: points };
    } else {
      forwardCharts = { points: points, benchmark: bench };
    }

    var backtestCharts;
    if (gapReason) {
      backtestCharts = {
        placeholder: gapReason + " Chart coming.",
        placeholderTitle: "Chart coming",
        published: false
      };
    } else if (btPoints.length < 2) {
      backtestCharts = { placeholder: "Chart coming", placeholderTitle: "Chart coming" };
    } else {
      backtestCharts = {
        points: btPoints,
        benchmark: btBench,
        published: true,
        sourcePath: "data/backtest_by_year.json",
        asOf: (backtestRec && backtestRec.equityFrom2020 && backtestRec.equityFrom2020.endDate) || null
      };
    }

    var deskNotes = strategy.forward
      ? '<details class="lab-more"><summary>Published forward note</summary><p>' + esc(strategy.forward) + "</p><p class=\"meta\">" + esc(strategy.window || "") + "</p></details>"
      : "";
    return withDeepLink({
      id: strategyId(strategy),
      lab: deskLab(strategy),
      forwardNotes: deskNotes,
      displayName: displayName(strategy),
      family: familyOf(strategy),
      status: statusLabel(strategy, "desk"),
      stale: isStale(strategy),
      over_10pct_dd: !!(fwdDd != null && fwdDd < -0.10) || !!(btDd != null && btDd < -0.10),
      forwardMaxDd: fwdDd,
      backtestMaxDd: btDd,
      plain: strategy.plain || (strategy.rules || []).slice(0, 2).join(" "),
      why: whyText(strategy),
      whyFail: failText(strategy),
      rules: strategy.rules || [],
      stats: stats,
      forwardHtml: forwardHtml,
      dataSource: meta.source || (global.SIFT && SIFT.source) || "Desk paper records",
      costs: (backtestRec && backtestRec.costs) || "See strategy rules",
      lastUpdated: strategy.asOfLabel || strategy.asOf || (global.SIFT && SIFT.lastUpdatedET) || "",
      forwardCharts: forwardCharts,
      backtestCharts: backtestCharts
    });
  }

  function fromNewExperiment(s) {
    var points = normalizePoints(s.equity_curve);
    var bt = s.backtest || {};
    var btPoints = normalizePoints(bt.equity_curve);
    var btBench = normalizePoints(bt.benchmark_curve);
    var fwdBench = [];
    if (s.benchmark_equity != null && points.length) {
      /* forward benchmark often a scalar only — do not invent a path */
      fwdBench = [];
    }
    var fwdDd = s.max_drawdown != null ? s.max_drawdown : maxDrawdown(points);
    var btDd = bt.max_drawdown != null ? bt.max_drawdown : maxDrawdown(btPoints);
    var oos = bt.out_of_sample || (bt.extra && bt.extra.out_of_sample);
    var full = bt.full_sample || (bt.extra && bt.extra.full_sample);
    var stats = buildStatsFromSeries(btPoints, bt, {
      daily: btPoints.length > 5,
      fullLabel: full && full.start ? full.start + " → " + full.end : (bt.start && bt.end ? bt.start + " → " + bt.end : "—"),
      oosLabel: oos && oos.start ? oos.start + " → " + oos.end : (bt.holdout_start ? bt.holdout_start + " → " + bt.holdout_end : "—"),
      vsBench: bt.benchmark_gap
    });
    var days = s.days_running != null ? s.days_running : daySpan(points);
    var benchName = s.benchmark_key
      ? String(s.benchmark_key).replace(/^benchmark_/, "").replace(/_/g, " ").toUpperCase()
      : "Benchmark";
    var gapPts = (s.return != null && s.benchmark_return != null && Number.isFinite(s.return) && Number.isFinite(s.benchmark_return))
      ? (s.return - s.benchmark_return) * 100
      : null;
    var gapText = gapPts == null
      ? "Not reported"
      : ((gapPts > 0 ? "+" : gapPts < 0 ? "−" : "") + Math.abs(gapPts).toFixed(2) + " pts vs " + benchName);
    var exposureText = s.exposure == null
      ? "Not reported"
      : (s.exposure < 0.005 || /cash/i.test(String(s.status || ""))
        ? "In cash (0% exposure)"
        : (s.exposure * 100).toFixed(1) + "% exposed");
    var histWarn = historicalDdWarning(s);
    var forwardHtml =
      "<p class=\"fs-ledger-label\">Forward ledger</p>" +
      "<p>Current equity: <b>" + esc(money(s.equity)) + "</b> (" + esc(pct(s.return)) + " forward)</p>" +
      "<p>Days tracked: " + esc(days == null ? "Not reported" : String(days)) +
      " · " + esc(exposureText) + "</p>" +
      "<p>Forward max drawdown: " + esc(pct(fwdDd)) + "</p>" +
      histWarn +
      "<p>" + esc(benchName) + " matching-period return: " + esc(pct(s.benchmark_return)) +
      " · " + esc(gapText) + "</p>" +
      "<p>Window: " + esc((s.forward_start || "") + " → " + (s.as_of || "")) + "</p>" +
      (days != null && days < 90 ? '<p class="meta">Too early to tell (under 90 days).</p>' : "") +
      (s.note ? "<p>" + esc(s.note) + "</p>" : "") +
      "<h3>Simulated fill log</h3>" + fillLogHtml(s.fills);

    var forwardCharts = points.length < 2
      ? { points: points, placeholder: points.length ? "Series too short to plot." : "No forward marks yet.", shortReason: "Need at least two marks." }
      : { points: points, benchmark: fwdBench };

    var backtestCharts;
    if (bt.awaiting_verified_historical_data) {
      backtestCharts = {
        placeholderTitle: "Chart coming",
        placeholder: bt.awaiting_reason || "Awaiting verified historical data."
      };
    } else if (btPoints.length < 2) {
      backtestCharts = { placeholderTitle: "Chart coming", placeholder: "No published backtest equity curve." };
    } else {
      backtestCharts = {
        points: btPoints,
        benchmark: btBench,
        published: true,
        sourcePath: bt.equity_source_path || ("paper_tests/**/" + s.id + "/equity_backtest.csv"),
        asOf: bt.equity_as_of || bt.end
      };
    }

    var notes = "";
    if (s.claims_vs_reality) notes += '<p class="meta"><strong>Claims vs reality:</strong> ' + esc(s.claims_vs_reality) + "</p>";
    if (s.note) notes += '<p class="meta">' + esc(s.note) + "</p>";
    if (s.data_failure) notes += '<p class="meta lab-warn">Data note recorded by the updater: ' + esc(s.data_failure) + "</p>";
    var isCopy = /^FM-COPY-/.test(String(s.id));
    if (isCopy) notes += '<p class="meta">This bot paper-copies public disclosures. <a href="follow_money.html">Open Follow the Money →</a></p>';
    var lab = null;
    if (global.SiftLab) {
      try { lab = global.SiftLab.normalizeNeo(s, { source: isCopy ? "copy" : "new" }); } catch (err) { lab = null; }
    }
    return withDeepLink({
      id: s.id,
      lab: lab,
      forwardNotes: notes,
      displayName: displayName(s),
      family: familyOf(s),
      status: statusLabel(s, "new"),
      stale: isStale(s),
      halted: isHaltedStatus(s.status, s.halted),
      backtest: bt,
      over_10pct_dd: !!s.over_10pct_dd || !!(bt.over_10pct_dd) || (fwdDd != null && fwdDd < -0.10) || (btDd != null && btDd < -0.10),
      forwardMaxDd: fwdDd,
      backtestMaxDd: btDd,
      plain: (s.rules || []).slice(0, 2).join(" ") || s.name,
      why: whyText(s),
      whyFail: failText(s),
      rules: s.rules || [],
      stats: stats,
      forwardHtml: forwardHtml,
      dataSource: bt.data_source || s.source || "New experiment ledgers",
      costs: "1.5× desk fee/slippage (see rules)",
      lastUpdated: s.last_data_update || s.as_of || "",
      forwardCharts: forwardCharts,
      backtestCharts: backtestCharts
    });
  }

  function fromResearch(s, exp) {
    var points = normalizePoints(s.curve);
    var hold = normalizePoints(s.holdCurve);
    var f = s.full && s.full.strat ? s.full.strat : {};
    var h = s.full && s.full.hold ? s.full.hold : {};
    var stats = {
      cagr: f.cagr_pct != null ? f.cagr_pct / 100 : null,
      maxDd: f.max_dd_pct != null ? f.max_dd_pct / 100 : null,
      sharpe: f.sharpe,
      sortino: null,
      winRate: f.win_rate_pct != null ? f.win_rate_pct / 100 : null,
      trades: f.trades,
      exposure: f.exposure_pct != null ? f.exposure_pct / 100 : null,
      fullLabel: (s.full && s.full.from ? s.full.from + " → " + s.full.to : "—"),
      oosLabel: (s.recent && s.recent.from ? "Recent " + s.recent.from + " → " + s.recent.to : "—"),
      vsBench: f.total_return_pct != null && h.total_return_pct != null
        ? (f.total_return_pct - h.total_return_pct) / 100
        : null,
      methodNote: "Sortino: — (research curves are month-end, not daily). Stats from frozen research results."
    };
    var forwardHtml = '<p class="meta">Historical backtest only — no forward paper book for this research entry.</p>';
    return withDeepLink({
      id: s.key,
      defaultView: "backtest",
      noTradeLog: true,
      displayName: displayName(s),
      family: familyOf(s),
      status: "Historical backtest",
      stale: isStale(s),
      over_10pct_dd: s.ddLimit === "FAIL" || (stats.maxDd != null && stats.maxDd < -0.10),
      forwardMaxDd: null,
      backtestMaxDd: stats.maxDd,
      plain: s.plain,
      why: whyText(s),
      whyFail: s.interpretation || failText(s),
      rules: s.rules || [],
      stats: stats,
      forwardHtml: forwardHtml,
      dataSource: (exp && exp.folder) || "research frozen run",
      costs: s.feePct != null ? (Number(s.feePct).toFixed(2) + "% per side") : "See run method",
      lastUpdated: (exp && exp.date) || "",
      forwardCharts: {
        placeholderTitle: "No forward marks",
        placeholder: "Research entries are historical backtests only."
      },
      backtestCharts: points.length < 2
        ? { placeholderTitle: "Chart coming", placeholder: "Curve missing." }
        : {
          points: points,
          benchmark: hold,
          published: true,
          sourcePath: (exp && exp.folder ? exp.folder + "/curves_weekly.json" : "research curves"),
          asOf: s.full && s.full.to
        }
    });
  }

  function labSummaryHtml(title, r, window) {
    if (!r) return "<h3>" + esc(title) + '</h3><p class="meta">Not available. The candles could not be loaded or replayed.</p>';
    var gap = r.return != null && r.benchmark != null ? (r.return - r.benchmark) * 100 : null;
    var UI = labUI();
    var vh = function (v, f, o) { return UI ? UI.valueHtml(v, f, o) : esc(f(v)); };
    var pctF = function (v) { return pct(v); };
    var ptsF = function (v) { return (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(2) + " pts"; };
    return "<h3>" + esc(title) + '</h3><p class="meta">' + esc(window) + "</p>" +
      '<dl class="fs-statgrid">' +
      '<div class="fs-stat"><dt>Replay return</dt><dd>' + vh(r.return, pctF, {}) + '<span class="lab-unit">% of the $10,000 book</span></dd></div>' +
      '<div class="fs-stat"><dt>Buy-and-hold, same entry cost</dt><dd>' + vh(r.benchmark, pctF, {}) + '<span class="lab-unit">% over the same window</span></dd></div>' +
      '<div class="fs-stat"><dt>Difference</dt><dd>' + vh(gap, ptsF, {}) + '<span class="lab-unit">percentage points</span></dd></div>' +
      '<div class="fs-stat"><dt>Max drawdown (replay)</dt><dd>' + vh(r.maxDrawdown, function (v) { return (v < 0 ? "−" : "") + (Math.abs(v) * 100).toFixed(2) + "%"; }, { tone: r.maxDrawdown < -0.00005 ? "down" : "zero" }) + '<span class="lab-unit">peak to trough</span></dd></div>' +
      '<div class="fs-stat"><dt>Position at the end</dt><dd>' + esc(r.position || "Not reported") + "</dd></div>" +
      '<div class="fs-stat"><dt>Simulated fills</dt><dd>' + esc(String((r.fills || []).length)) + "</dd></div></dl>" +
      (r.halted ? '<p><span class="fs-dd fs-dd-halt">Halted · in cash</span> The lab rule halts the bot after a 10% drawdown from peak daily closing equity; this replay hit it.</p>' : "") +
      (r.maxDrawdown != null && r.maxDrawdown <= -0.10 && !r.halted ? '<p><span class="fs-dd fs-dd-fwd">⚠ Drawdown limit breached</span></p>' : "");
  }

  function labLedger(result, pair) {
    var LAB = global.SiftLab;
    if (!LAB || !result) return null;
    var fills = (result.fills || []).map(function (f) {
      return { timestamp: f.date, side: f.side, symbol: pair, price: f.price, qty: f.units, fees: f.fee };
    });
    return LAB.buildLedger(fills, { complete: true });
  }

  function labTradeHtml(pair, fwd, hist) {
    var UI = labUI();
    if (!UI) return "<p class=\"meta\">Fill log unavailable.</p>";
    var out = '<p class="fs-hist-label"><strong>Simulated fills from a candle replay.</strong> These are not recorded paper trades. Costs are 0.375% of notional per fill.</p>';
    function section(title, led, prefix, open) {
      if (!led) return "<h3>" + esc(title) + '</h3><p class="meta">Not available.</p>';
      var st = { ledger: led, notStarted: false, position: { kind: "replay" }, fillsRecorded: led.fills.length, events: [], source: "lab" };
      return '<details class="lab-more"' + (open ? " open" : "") + "><summary>" + esc(title) + " · " + led.fills.length + " fills</summary>" + UI.tradeLogHtml(st, { prefix: prefix, noun: "simulated fill" }) + "</details>";
    }
    out += section("Forward candle replay (since Nov 29, 2026)", fwd, "fwd-", true);
    out += section("Historical candle replay (Jan 1, 2021 to Nov 27, 2026)", hist, "hist-", false);
    return out;
  }

  function fromCryptoLab(s, pair, result, mode, forward) {
    mode = mode || "historical";
    var fwd = forward && forward.result ? forward.result : null;
    var pairLinks = ["BTC-USD", "ETH-USD"].map(function (p) {
      return p === pair ? "<strong>" + esc(p) + "</strong>" : '<a href="bots.html?lab=' + encodeURIComponent(s.name) + "&amp;pair=" + encodeURIComponent(p) + '">' + esc(p) + "</a>";
    }).join(" · ");
    var fwdStatus = forward && forward.status ? '<p class="meta" role="status">' + esc(forward.status) + "</p>" : "";
    var replayHtml =
      '<p class="fs-hist-label"><strong>Candle replay.</strong> Computed in your browser from Coinbase daily candles: a snapshot through Nov 27, 2026 plus completed candles fetched when this page opens. It is not a recorded paper ledger, so it has no recorded test age or closed-trade record.</p>' +
      "<p>Pair: " + pairLinks + ' · <a href="data/crypto-paper/' + esc(pair) + '.csv" download>Download daily candles</a></p>' +
      labSummaryHtml("Forward candle replay", fwd, "Starts Nov 29, 2026 UTC with a fresh $10,000 book.") + fwdStatus +
      labSummaryHtml("Historical candle replay", result, "Jan 1, 2021 to Nov 27, 2026 UTC. Historical, not forward.");
    var fillsHist = (result && result.fills) || [];
    var labHalted = !!(fwd && fwd.halted);
    return withDeepLink({
      id: "lab:" + s.name + ":" + pair,
      lab: null,
      replayHtml: replayHtml,
      defaultView: "replay",
      tradeHtml: labTradeHtml(pair, labLedger(fwd, pair), labLedger(result, pair)),
      displayName: displayName(s),
      family: familyOf(s),
      status: "Candle replay",
      stale: isStale(s),
      halted: labHalted,
      over_10pct_dd: !!(result && result.maxDrawdown <= -0.10),
      forwardMaxDd: fwd ? fwd.maxDrawdown : null,
      backtestMaxDd: result ? result.maxDrawdown : null,
      plain: s.plain || "",
      why: s.why || "",
      whyFail: s.why_fail || "",
      rules: s.rules || [],
      stats: {
        cagr: null,
        maxDd: result && result.maxDrawdown,
        sharpe: null,
        sortino: null,
        winRate: null,
        trades: fillsHist.length,
        exposure: null,
        fullLabel: "2021-01-01 → 2026-11-27 (candle snapshot)",
        oosLabel: "—",
        vsBench: result ? result.return - result.benchmark : null,
        methodNote: "Lab cards publish simulated fills and summary returns; equity curves are not stored as a separate series."
      },
      forwardHtml: "",
      dataSource: "data/crypto-paper/" + pair + ".csv (Coinbase Exchange daily candles)",
      costs: "0.375% per fill; 25% of cash per entry",
      lastUpdated: (fwd && fwd.end) || (result && result.end),
      forwardCharts: { placeholderTitle: "Chart coming", placeholder: "Forward lab equity path is not published as a stored series." },
      backtestCharts: { placeholderTitle: "Chart coming", placeholder: "Historical lab equity path is not published as a stored series; the replay summary and simulated fills are the record." }
    });
  }

  function fromMemescan(board) {
    board = board || {};
    return {
      id: "memescan-v2",
      noTradeLog: true,
      displayName: "Memescan Audit Book",
      family: "Memecoin Bot Strategy",
      status: "New experiment",
      stale: false,
      over_10pct_dd: false,
      forwardMaxDd: null,
      backtestMaxDd: null,
      plain: board.banner || "Paper memecoin audit book. Not financial advice.",
      why: board.why || board.why_v2 || "",
      whyFail: "Most memecoins go to zero; checklist false negatives and positives are both expected. Paper fills include 1.5% slippage + fees per side.",
      rules: [
        "Paper only. No wallet. No live orders.",
        "Rule change started November 25, 2026 (memescan audit v2).",
        "Graded names use the published checklist; this row aggregates the paper book.",
      ],
      stats: {
        cagr: null, maxDd: null, sharpe: null, sortino: null,
        winRate: null, trades: null, exposure: null,
        fullLabel: "—", oosLabel: "—", vsBench: null,
        methodNote: "Aggregate memescan board row; per-mint curves are not a single strategy equity series."
      },
      forwardHtml: '<p class="meta">See memescan.html for audits and graded names. Fill log not published for this aggregate row.</p>',
      dataSource: "memescan/data/board.json",
      costs: "1.5% slippage + fees per side (paper)",
      lastUpdated: board.generated_at || "",
      forwardCharts: { placeholderTitle: "Chart coming", placeholder: "Aggregate memescan book has no single published equity curve." },
      backtestCharts: { placeholderTitle: "Chart coming", placeholder: "No historical equity series for the aggregate audit book." }
    };
  }

  global.SiftFactsheet = {
    FAMILIES: FAMILIES,
    displayName: displayName,
    strategyId: strategyId,
    familyOf: familyOf,
    normalizePoints: normalizePoints,
    downsample: downsample,
    maxDrawdown: maxDrawdown,
    sortinoFromDaily: sortinoFromDaily,
    render: render,
    fromDesk: fromDesk,
    fromNewExperiment: fromNewExperiment,
    fromResearch: fromResearch,
    fromCryptoLab: fromCryptoLab,
    fromMemescan: fromMemescan,
    ensureChartsLib: ensureChartsLib,
    statusLabel: statusLabel,
    isStale: isStale,
    whyText: whyText,
    failText: failText,
    drawdownState: drawdownState,
    ddBadge: ddBadge,
    ddBadgeFromStrategy: ddBadgeFromStrategy,
    historicalDdWarning: historicalDdWarning,
    isHaltedStatus: isHaltedStatus
  };
})(typeof window !== "undefined" ? window : globalThis);
