/* Paper Strategy Lab model. Pure data logic, no DOM, so it runs in the browser and in node tests.
   Reads only fields that already exist in data.js (SIFT), new_experiments_data.js (NEW_EXPERIMENTS)
   and data/follow_money_bots.json. Nothing here invents a fill, closed trade, benchmark or fee:
   anything a source does not record comes back as null and the UI says "Not reported". */
(function (global) {
  "use strict";

  var CAPITAL = 10000;
  var STALE_DAYS = 4;          /* same threshold build_data.py uses to mark a desk card stale */
  var DD_LIMIT = -0.10;        /* the 10% desk drawdown policy */
  var EARLY_DAYS = 90;         /* methodology: under 90 days is "too early to tell" */
  var EVIDENCE_DAYS = 365;     /* scoreboard: 12 months of forward paper results */
  var DEFAULT_MIN_CLOSED = 15; /* display setting; overridden by SIFT_CONFIG.FORWARD_RESULTS_MIN_CLOSED_TRADES */

  var BENCH_NAMES = {
    spy: ["SPY", "SPY buy-and-hold"],
    qqq: ["QQQ", "QQQ buy-and-hold"],
    soxx: ["SOXX", "SOXX buy-and-hold"],
    btc: ["BTC", "BTC buy-and-hold"],
    tbill: ["T-bill", "T-bill (BIL) yield"],
    bil: ["T-bill", "T-bill (BIL) yield"],
    drift: ["50/50 drift", "50/50 BTC/ETH buy-and-hold (drift)"],
    monthly: ["50/50 monthly", "Calendar-monthly 50/50 BTC/ETH rebalance"],
    passive5: ["5-ETF mix", "Passive 5-ETF equal weight"],
    "50_50": ["50/50", "50/50 BTC/ETH"],
    "60_40": ["60/40", "60/40 SPY/TLT"],
    baseline: ["Grade plan", "Current memescan grade plan, same entries and tickets"]
  };

  function isNum(v) { return typeof v === "number" && isFinite(v); }
  function dayOf(v) {
    var m = /^(\d{4}-\d{2}-\d{2})/.exec(String(v == null ? "" : v));
    return m ? m[1] : null;
  }
  function dayMs(day) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day || "");
    return m ? Date.UTC(+m[1], +m[2] - 1, +m[3]) : NaN;
  }
  function daysBetween(a, b) {
    var x = dayMs(dayOf(a)), y = dayMs(dayOf(b));
    return isFinite(x) && isFinite(y) ? Math.max(0, Math.round((y - x) / 86400000)) : null;
  }
  function normalizePoints(points) {
    return (points || []).map(function (p) {
      return Array.isArray(p) ? { date: p[0], equity: Number(p[1]) } : { date: p.date, equity: Number(p.equity) };
    }).filter(function (p) { return p.date && isFinite(p.equity); });
  }
  function maxDrawdown(points) {
    if (!points || !points.length) return null;
    var peak = points[0].equity, worst = 0;
    points.forEach(function (p) {
      peak = Math.max(peak, p.equity);
      if (peak > 0) worst = Math.min(worst, p.equity / peak - 1);
    });
    return worst;
  }
  function configValue(name, fallback) {
    var cfg = global.SIFT_CONFIG || {};
    return isNum(cfg[name]) ? cfg[name] : fallback;
  }
  function benchNames(key, fallbackName) {
    var k = String(key || "").replace(/^benchmark_/, "");
    if (BENCH_NAMES[k]) return { short: BENCH_NAMES[k][0], long: BENCH_NAMES[k][1] };
    if (fallbackName) {
      var short = String(fallbackName).replace(/\s*buy-and-hold\s*/i, "").trim() || fallbackName;
      return { short: short, long: fallbackName };
    }
    return k ? { short: k.replace(/_/g, " ").toUpperCase(), long: k.replace(/_/g, " ").toUpperCase() } : { short: "Benchmark", long: "Benchmark" };
  }
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function plainDay(day) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(day || "");
    return m ? MONTHS[+m[2] - 1] + " " + (+m[3]) + ", " + m[1] : String(day || "");
  }
  function oneLine(text, max) {
    var t = String(text || "").replace(/\s+/g, " ").trim();
    if (t.length <= max) return t;
    var cut = t.slice(0, max);
    var space = cut.lastIndexOf(" ");
    return (space > max * 0.6 ? cut.slice(0, space) : cut).replace(/[\s,;:.]+$/, "") + "…";
  }
  function withParams(href, params) {
    var out = href;
    Object.keys(params).forEach(function (k) {
      if (params[k] == null || params[k] === "") return;
      out += (out.indexOf("?") >= 0 ? "&" : "?") + k + "=" + encodeURIComponent(params[k]);
    });
    return out;
  }

  /* ---------- ledger: fills -> position episodes -> closed trades ---------- */

  function parseFill(f, i) {
    var raw = String(f.side == null ? "" : f.side).trim();
    var side = /^buy/i.test(raw) ? "buy" : /^sell/i.test(raw) ? "sell" : "other";
    var ts = f.timestamp || f.date || "";
    var qty = f.qty != null && f.qty !== "" ? Number(f.qty) : (f.shares != null ? Number(f.shares) : (f.units != null ? Number(f.units) : NaN));
    var fees = f.fees != null && f.fees !== "" ? Number(f.fees) : (f.fee != null && f.fee !== "" ? Number(f.fee) : null);
    var pnl = f.pnl != null && f.pnl !== "" ? Number(f.pnl) : null;
    var day = dayOf(ts);
    var ms = /^\d{4}-\d{2}-\d{2}$/.test(String(ts)) ? dayMs(ts) : Date.parse(ts);
    return {
      i: i,
      id: "f" + i,
      ts: ts,
      day: day,
      ms: isFinite(ms) ? ms : dayMs(day),
      side: side,
      rawSide: raw,
      symbol: String(f.symbol || "").trim(),
      price: f.price != null && f.price !== "" ? Number(f.price) : NaN,
      qty: qty,
      fees: fees != null && isFinite(fees) ? fees : null,
      pnl: pnl != null && isFinite(pnl) ? pnl : null,
      reason: String(f.reason || "")
    };
  }

  /* A closed trade is a position episode for one symbol that goes from flat to flat.
     Realized P&L = sell proceeds - buy cost - recorded fees. If every sell in the episode carries
     its own recorded pnl, the recorded figures win. An episode that is still open (for example a
     grid that keeps inventory) is never reported as closed, and a sell by itself never is. */
  function buildLedger(rawFills, opts) {
    opts = opts || {};
    var fills = (rawFills || []).map(parseFill);
    var open = {};
    var entries = [];
    var closedEntries = [];

    function finish(ep, closedOk) {
      var sells = ep.fills.filter(function (f) { return f.side === "sell"; });
      var buyFees = 0, allFees = 0, feesComplete = true;
      ep.fills.forEach(function (f) {
        if (f.fees == null) feesComplete = false; else { allFees += f.fees; if (f.side === "buy") buyFees += f.fees; }
      });
      var recordedAll = sells.length > 0 && sells.every(function (f) { return f.pnl != null; });
      var computed = ep.proceeds - ep.cost - allFees;
      var pnl = recordedAll ? sells.reduce(function (a, f) { return a + f.pnl; }, 0) : computed;
      var basis = ep.cost + buyFees;
      return {
        pnl: closedOk ? pnl : null,
        pnlPct: closedOk && basis > 0 ? pnl / basis : null,
        basis: recordedAll ? "recorded" : "fills",
        feesComplete: feesComplete,
        fees: allFees,
        cost: ep.cost,
        proceeds: ep.proceeds
      };
    }

    fills.forEach(function (f) {
      var valid = f.side !== "other" && f.price > 0 && f.qty > 0 && f.symbol;
      if (!valid) {
        entries.push({ kind: "single", status: "other", symbol: f.symbol, fills: [f], lastDay: f.day, lastMs: f.ms });
        return;
      }
      var ep = open[f.symbol];
      if (f.side === "buy") {
        if (!ep) {
          ep = open[f.symbol] = { kind: "episode", symbol: f.symbol, fills: [], qty: 0, bought: 0, cost: 0, proceeds: 0, valid: true };
          entries.push(ep);
        }
        ep.fills.push(f);
        ep.qty += f.qty; ep.bought += f.qty; ep.cost += f.qty * f.price;
      } else if (!ep) {
        entries.push({ kind: "single", status: "unmatched", symbol: f.symbol, fills: [f], lastDay: f.day, lastMs: f.ms });
      } else {
        ep.fills.push(f);
        ep.qty -= f.qty; ep.proceeds += f.qty * f.price;
        var tol = 1e-9 + 1e-7 * ep.bought;
        if (ep.qty < -tol) ep.valid = false;
        if (Math.abs(ep.qty) <= tol) {
          ep.closedFill = f;
          ep.closed = true;
          delete open[f.symbol];
        }
      }
    });

    entries.forEach(function (e) {
      var last = e.fills[e.fills.length - 1];
      e.lastDay = last.day; e.lastMs = last.ms;
      e.firstDay = e.fills[0].day;
      e.id = "e" + e.fills[0].i;
      if (e.kind === "episode") {
        if (e.closed && e.valid) {
          var res = finish(e, true);
          e.status = "closed";
          e.pnl = res.pnl; e.pnlPct = res.pnlPct; e.basis = res.basis; e.feesComplete = res.feesComplete; e.fees = res.fees;
          e.cost = res.cost; e.proceeds = res.proceeds;
          e.closedDay = e.closedFill.day;
          closedEntries.push(e);
        } else {
          e.status = e.valid ? "open" : "unmatched";
          var o = finish(e, false);
          e.feesComplete = o.feesComplete; e.fees = o.fees; e.cost = o.cost; e.proceeds = o.proceeds;
          e.partialSells = e.fills.filter(function (f) { return f.side === "sell"; }).length;
        }
      }
    });

    entries.sort(function (a, b) { return (b.lastMs - a.lastMs) || (b.fills[0].i - a.fills[0].i); });
    var wins = 0, losses = 0, flat = 0;
    closedEntries.forEach(function (e) {
      if (e.pnl > 0.005) wins += 1; else if (e.pnl < -0.005) losses += 1; else flat += 1;
    });
    var complete = opts.complete !== false;
    return {
      fills: fills,
      entries: entries,
      closed: closedEntries,
      complete: complete,
      closedCount: complete ? closedEntries.length : null,
      wins: complete ? wins : null,
      losses: complete ? losses : null,
      flat: complete ? flat : null
    };
  }

  function closeLabel(pnl) {
    if (pnl > 0.005) return { label: "Closed for a gain", tone: "gain" };
    if (pnl < -0.005) return { label: "Closed for a loss", tone: "loss" };
    return { label: "Closed at break-even", tone: "flat" };
  }

  /* ---------- holdings and position text ---------- */

  function holdingsOfNeo(s) {
    var ld = s.latest_decision || {}, st = s.state || {};
    var out = [], seen = {};
    function add(symbol, qty, weight) {
      symbol = String(symbol || "").trim();
      if (!symbol || /^cash$/i.test(symbol) || seen[symbol]) return;
      seen[symbol] = true;
      out.push({ symbol: symbol, qty: isNum(qty) && qty > 0 ? qty : null, weight: isNum(weight) && weight > 0 ? weight : null });
    }
    function fromMap(map, mode) {
      if (!map || typeof map !== "object" || Array.isArray(map)) return;
      Object.keys(map).forEach(function (k) {
        var v = map[k];
        if (v && typeof v === "object") add(k, v.shares || v.qty, null);
        else if (isNum(v) && v > 0) add(k, mode === "qty" ? v : null, mode === "weight" ? v : null);
      });
    }
    fromMap(st.holdings, "qty");
    fromMap(ld.holdings, "qty");
    fromMap(ld.positions, "qty");
    fromMap(st.positions, "qty");
    fromMap(ld.haa, "weight");
    fromMap(ld.perm, "weight");
    if (typeof ld.holding === "string") add(ld.holding, ld.shares, null);
    else if (Array.isArray(ld.holding)) ld.holding.forEach(function (h) { add(h, null, null); });
    if (isNum(st.btc) && st.btc > 0) add("BTC", st.btc, null);
    if (isNum(st.eth) && st.eth > 0) add("ETH", st.eth, null);
    if (isNum(st.spot_units) && st.spot_units > 0) add("BTC", st.spot_units, null);
    if (isNum(st.short_notional) && st.short_notional > 0) add("BTC-PERP short hedge", null, null);
    if (isNum(st.shares) && st.shares > 0 && st.symbol) add(st.symbol, st.shares, null);
    return out;
  }

  function pendingOfNeo(s) {
    var st = s.state || {}, ld = s.latest_decision || {};
    if (st.pending_sell) return "sell queued for " + dayOf(st.pending_sell);
    if (st.pending && typeof st.pending === "object") return "order queued for the next open";
    var pb = st.pending_buys || ld.pending_buys, ps = st.pending_sells || ld.pending_sells;
    var nb = Array.isArray(pb) ? pb.length : (pb && typeof pb === "object" ? Object.keys(pb).length : 0);
    var ns = Array.isArray(ps) ? ps.length : (ps && typeof ps === "object" ? Object.keys(ps).length : 0);
    if (nb || ns) return (nb ? nb + " buy" + (nb === 1 ? "" : "s") : "") + (nb && ns ? " and " : "") + (ns ? ns + " sell" + (ns === 1 ? "" : "s") : "") + " queued for the next open";
    return null;
  }

  var PLAIN_SIGNALS = { invested: 1, cash: 1, hold: 1, awaiting: 1, none: 1, no_signal: 1 };
  function signalOfNeo(s) {
    var sig = String(s.last_signal || "").trim();
    if (!sig || PLAIN_SIGNALS[sig.toLowerCase()]) return null;
    return sig.replace(/_/g, " ");
  }

  function positionNeo(s, holdings, pending) {
    var cash = (s.exposure != null && s.exposure < 0.005) || /cash/i.test(String(s.status || ""));
    var kind, text;
    if (holdings.length) {
      kind = "holding";
      var names = holdings.slice(0, 4).map(function (h) { return h.symbol; });
      text = "Holding " + names.join(", ") + (holdings.length > 4 ? " +" + (holdings.length - 4) + " more" : "");
    } else if (cash) {
      kind = "cash";
      text = "In cash";
    } else {
      kind = "unknown";
      text = "Position not reported";
    }
    var waiting = kind === "cash" && !pending;
    return { kind: kind, text: text, waiting: waiting, pending: pending, holdings: holdings };
  }

  function positionDesk(s) {
    var text = s.forward || "";
    var held = text.match(/holds ([A-Z0-9][A-Z0-9.-]*(?:\s*,\s*[A-Z0-9][A-Z0-9.-]*)*)\s+as of/);
    var holdings = [];
    var pos;
    if (s.planned) return { kind: "notstarted", text: "Not started", waiting: false, pending: null, holdings: [] };
    if (held) {
      holdings = held[1].split(",").map(function (x) { return { symbol: x.trim(), qty: null, weight: null }; }).filter(function (h) { return h.symbol; });
      pos = { kind: "holding", text: "Holding " + holdings.slice(0, 4).map(function (h) { return h.symbol; }).join(", ") + (holdings.length > 4 ? " +" + (holdings.length - 4) + " more" : "") };
    } else {
      var open = text.match(/(\d+)\s+positions? open/);
      var queued = text.match(/First buys queued for the next close:\s*([^.]+)/);
      if (open && Number(open[1]) > 0) pos = { kind: "holding", text: open[1] + " open position" + (open[1] === "1" ? "" : "s") + " (symbols not listed)" };
      else if (/flat by the close/i.test(s.plain || "")) pos = { kind: "cash", text: "Flat by the close" };
      else if (/100%\s*cash|\bin cash\b|waiting in cash|No buy signal|\bflat\b/i.test(text) || /cash/i.test(String(s.change || "")) || queued || (open && Number(open[1]) === 0)) {
        pos = { kind: "cash", text: "In cash" };
        if (queued) return { kind: "cash", text: "In cash", waiting: false, pending: "buys queued for the next close: " + queued[1].trim(), holdings: [] };
      } else pos = { kind: "unknown", text: "Position not reported" };
    }
    return { kind: pos.kind, text: pos.text, waiting: pos.kind === "cash", pending: null, holdings: holdings };
  }

  /* ---------- normalizers ---------- */

  function isViral(s) {
    return !!(s.viral_claim_check || s.viral_prompt_check || /viral/i.test(String(s.badge || "")));
  }
  function isExcludedFromRankings(s) {
    if (!s) return false;
    if (s.excluded_from_rankings) return true;
    var blob = [s.id, s.name, s.display_name, s.reason_excluded, s.note].filter(Boolean).join(" ");
    if (/\bDESK-BOT-EXISTING\b/i.test(blob)) return true;
    return /\bb1\b|\bb2\b/i.test(blob) && /vol-?\s*target/i.test(blob);
  }

  function drawdownFlags(fwdDd, hist, status, haltedFlag) {
    var halted = haltedFlag === true || /\bhalt/i.test(String(status || ""));
    return {
      forward: isNum(fwdDd) && fwdDd < DD_LIMIT,
      historical: !!(hist && ((isNum(hist.maxDd) && hist.maxDd < DD_LIMIT) || hist.over)),
      halted: halted
    };
  }

  function finalize(st, ctx) {
    var ref = ctx && ctx.ref;
    st.lastMarkDay = dayOf(st.lastMark);
    if (!st.stale && ref && st.lastMarkDay && !st.notStarted) {
      var age = daysBetween(st.lastMarkDay, ref);
      if (age != null && age > STALE_DAYS) st.stale = true;
    }
    st.early = st.days != null && st.days < EARLY_DAYS;
    st.diffPts = isNum(st.ret) && isNum(st.benchRet) ? (st.ret - st.benchRet) * 100 : null;
    st.breach = drawdownFlags(st.maxDd, st.hist, st.status, st.haltedFlag);
    st.stage = evidenceStage(st);
    return st;
  }

  function normalizeNeo(s, opts) {
    opts = opts || {};
    var ctx = opts.ctx;
    var source = opts.source || (/^FM-COPY-/.test(String(s.id)) ? "copy" : "new");
    var curve = normalizePoints(s.equity_curve);
    var bench = normalizePoints(s.forward_benchmark_curve || (source === "copy" ? s.benchmark_curve : null));
    var benchMatch = curve.length >= 2 && bench.length >= 2 && bench[0].date === curve[0].date && bench[bench.length - 1].date === curve[curve.length - 1].date;
    var names = benchNames(s.benchmark_key);
    var recorded = s.fills || [];
    var rawFills = s.forward_fills || recorded;
    var recordedCount = s.forward_trades;
    var complete = s.forward_fills ? s.forward_ledger_complete !== false : (recordedCount == null ? false : recorded.length === recordedCount);
    var ledger = buildLedger(rawFills, { complete: complete });
    var holdings = holdingsOfNeo(s);
    var pending = pendingOfNeo(s);
    var bt = s.backtest || {};
    var stale = /stale/i.test(String(s.status || "")) || !!s.data_failure;
    var rules = s.rules || [];
    var st = {
      key: (source === "copy" ? "copy-" : "neo-") + s.id,
      id: s.id,
      source: source,
      name: s.display_name || s.name,
      fullName: s.name,
      rule: source === "copy" ? oneLine(s.why, 170) : oneLine(rules.slice(0, 2).join(" "), 170),
      why: s.why || "",
      family: (s.family === "Stock Strategy" || s.category === "Stock Strategy" || /^S-NEW/.test(String(s.id))) ? "stocks" : "crypto",
      href: (source === "copy" ? "bots.html?id=" : "bots.html?id=") + encodeURIComponent(s.id),
      experiment: source !== "copy" && !!s.experiment_label ? "New experiment" : null,
      viral: isViral(s),
      excluded: isExcludedFromRankings(s),
      planned: false,
      notStarted: curve.length === 0 && !isNum(s.equity),
      start: s.forward_start || null,
      lastMark: s.last_data_update || s.as_of || null,
      days: isNum(s.days_running) ? s.days_running : daysBetween(s.forward_start, s.as_of),
      stale: stale,
      status: s.status || null,
      haltedFlag: s.halted === true,
      equity: isNum(s.equity) ? s.equity : null,
      ret: isNum(s.return) ? s.return : null,
      benchRet: isNum(s.benchmark_return) ? s.benchmark_return : null,
      benchKey: s.benchmark_key || null,
      benchName: names.short,
      benchLong: names.long,
      benchMatches: benchMatch,
      curve: curve,
      benchCurve: benchMatch ? bench : [],
      maxDd: isNum(s.max_drawdown) ? s.max_drawdown : (curve.length ? maxDrawdown(curve) : null),
      exposure: isNum(s.exposure) ? s.exposure : null,
      position: positionNeo(s, holdings, pending),
      signal: signalOfNeo(s),
      hist: s.backtest ? { maxDd: isNum(bt.max_drawdown) ? bt.max_drawdown : null, over: !!bt.over_10pct_dd, label: bt.label || "Historical backtest, not forward results", start: bt.start || null, end: bt.end || null } : null,
      ledger: ledger,
      fillsRecorded: isNum(recordedCount) ? recordedCount : null,
      closed: { count: ledger.closedCount, wins: ledger.wins, losses: ledger.losses, flat: ledger.flat }
    };
    st.events = ledgerEvents(st);
    return finalize(st, ctx);
  }

  function normalizeDesk(s, opts) {
    opts = opts || {};
    var ctx = opts.ctx;
    var capital = (global.SIFT && global.SIFT.capital) || CAPITAL;
    var planned = !!s.planned;
    var curve = normalizePoints(s.points);
    var bp = s.benchmark && s.benchmark.points ? normalizePoints(s.benchmark.points) : [];
    var match = !planned && curve.length >= 2 && bp.length >= 2 && bp[0].date === curve[0].date && bp[bp.length - 1].date === curve[curve.length - 1].date;
    var benchRet = match && bp[bp.length - 1].equity > 0 ? bp[bp.length - 1].equity / capital - 1 : null;
    var names = benchNames(null, s.benchmark && s.benchmark.name);
    var ret = planned ? null : (isNum(s.fwdPct) ? s.fwdPct / 100 : (isNum(s.latest) ? s.latest / capital - 1 : null));
    var closedText = String(s.forward || "").match(/(\d+)\s+closed(?:\s*\((\d+)\s+won,\s*(\d+)\s+lost)?/);
    var id = String(s.n).padStart(2, "0");
    var st = {
      key: "desk-" + s.n,
      id: id,
      n: s.n,
      source: "desk",
      name: s.display_name || s.name,
      fullName: s.name,
      rule: oneLine(s.plain || (s.rules || []).slice(0, 2).join(" "), 170),
      why: (s.why && s.why.text) || "",
      family: (global.SiftFactsheet && global.SiftFactsheet.familyOf ? global.SiftFactsheet.familyOf(s) : s.family) === "Stock Strategy" ? "stocks" : "crypto",
      href: "strategy.html?n=" + s.n,
      experiment: s.isNew ? "New experiment" : null,
      viral: false,
      excluded: isExcludedFromRankings(s),
      planned: planned,
      notStarted: planned || !curve.length,
      start: s.start || null,
      lastMark: s.asOf || null,
      days: planned ? null : daysBetween(s.start, s.asOf),
      stale: !!s.stale,
      status: planned ? "Not started" : "Forward paper",
      haltedFlag: false,
      equity: planned || !isNum(s.latest) ? null : s.latest,
      ret: ret,
      benchRet: benchRet,
      benchKey: null,
      benchName: names.short,
      benchLong: names.long,
      benchMatches: match,
      curve: planned ? [] : curve,
      benchCurve: match ? bp : [],
      maxDd: planned || !curve.length ? null : maxDrawdown(curve),
      exposure: null,
      position: positionDesk(s),
      signal: null,
      hist: null,
      ledger: null,
      fillsRecorded: null,
      closed: closedText ? { count: Number(closedText[1]), wins: closedText[2] != null ? Number(closedText[2]) : null, losses: closedText[3] != null ? Number(closedText[3]) : null, flat: null } : { count: null, wins: null, losses: null, flat: null }
    };
    if (st.position.kind === "cash") st.exposure = 0;
    st.events = [];
    return finalize(st, ctx);
  }

  function normalizeLab(def, pair) {
    var href = "bots.html?lab=" + encodeURIComponent(def.name) + "&pair=" + encodeURIComponent(pair || "BTC-USD");
    return {
      key: "lab-" + def.name,
      id: def.name,
      source: "lab",
      name: def.display_name || def.name,
      fullName: def.name,
      rule: oneLine(def.plain || "", 170),
      why: def.why || "",
      family: "crypto",
      href: href,
      experiment: "New experiment",
      viral: false, excluded: false, planned: false, notStarted: false,
      start: null, lastMark: null, days: null, stale: false,
      status: "Candle replay",
      haltedFlag: false,
      equity: null, ret: null, benchRet: null, benchKey: null, benchName: "BTC/ETH", benchLong: "Buy-and-hold with the same entry cost",
      benchMatches: false, curve: [], benchCurve: [], maxDd: null, exposure: null,
      position: { kind: "replay", text: "Candle replay, not a recorded ledger", waiting: false, pending: null, holdings: [] },
      signal: null, hist: null, ledger: null, fillsRecorded: null,
      closed: { count: null, wins: null, losses: null, flat: null },
      events: [], diffPts: null,
      breach: { forward: false, historical: false, halted: false },
      early: false,
      stage: { key: "replay", label: "Candle replay", note: "Computed in your browser from Coinbase daily candles." }
    };
  }

  /* ---------- evidence stage ---------- */

  function evidenceStage(st) {
    if (st.planned || st.notStarted) return { key: "notstarted", label: "Not started", note: "No paper account yet." };
    if (st.days == null) return { key: "unknown", label: "Test age not reported", note: "" };
    if (st.days < EARLY_DAYS) {
      return { key: "early", label: "Early results", note: "Still collecting data: " + st.days + " of " + EARLY_DAYS + " days. Too early to tell." };
    }
    if (st.days < EVIDENCE_DAYS) {
      return { key: "building", label: "Building evidence", note: st.days + " days tracked; the 12-month bar is " + EVIDENCE_DAYS + " days." };
    }
    return { key: "mature", label: "12+ months tracked", note: st.days + " days of forward marks." };
  }

  /* ---------- activity events ---------- */

  function ledgerEvents(st) {
    var ledger = st.ledger;
    if (!ledger) return [];
    var events = [];
    var groups = {};
    ledger.entries.forEach(function (entry) {
      entry.fills.forEach(function (f) {
        if (entry.status === "closed" && f === entry.closedFill) {
          var c = closeLabel(entry.pnl);
          events.push(makeEvent(st, {
            kind: "closed", label: c.label, tone: c.tone, day: entry.closedDay, ms: f.ms,
            symbols: [entry.symbol], pnl: entry.pnl, pnlPct: entry.pnlPct, entries: [entry], fills: entry.fills.length, fillRefs: entry.fills
          }));
          return;
        }
        var kind = f.side === "buy" ? "bought" : f.side === "sell" ? "sold" : "fill";
        var key = f.day + "|" + kind;
        var g = groups[key];
        if (!g) {
          g = groups[key] = { kind: kind, label: kind === "bought" ? "Bought" : kind === "sold" ? "Sold" : "Fill", tone: "neutral", day: f.day, ms: f.ms, symbols: [], fills: 0, entries: [], partial: false, rawSides: [], fillRefs: [] };
        }
        if (g.symbols.indexOf(f.symbol) < 0) g.symbols.push(f.symbol);
        if (f.rawSide && g.rawSides.indexOf(f.rawSide) < 0) g.rawSides.push(f.rawSide);
        if (g.entries.indexOf(entry) < 0) g.entries.push(entry);
        g.fills += 1;
        g.fillRefs.push(f);
        g.ms = Math.max(g.ms, f.ms);
        if (kind === "sold" && entry.kind === "episode") g.partial = true;
      });
    });
    Object.keys(groups).forEach(function (k) { events.push(makeEvent(st, groups[k])); });
    return events;
  }

  function makeEvent(st, e) {
    var entry = e.entries && e.entries.length === 1 ? e.entries[0] : null;
    var params = { view: "trades", trade: entry ? entry.id : null };
    return {
      id: st.key + ":" + e.kind + ":" + e.day + ":" + (entry ? entry.id : "multi"),
      kind: e.kind,
      label: e.label,
      tone: e.tone || "neutral",
      day: e.day,
      ms: e.ms,
      stratKey: st.key,
      stratId: st.id,
      stratName: st.name,
      family: st.family,
      symbols: e.symbols || [],
      fills: e.fills || 0,
      pnl: isNum(e.pnl) ? e.pnl : null,
      pnlPct: isNum(e.pnlPct) ? e.pnlPct : null,
      partial: !!e.partial,
      rawSides: e.rawSides || [],
      entryId: entry ? entry.id : null,
      fillRefs: e.fillRefs || [],
      href: withParams(st.href, params),
      source: "ledger"
    };
  }

  /* The desk daily-update log lists "#12 Name: bought A, B; sold C." per trading day (build_data.py _day_entry).
     It records the symbols and the date but no price, fee or P&L, so these rows are never a closed trade. */
  function parseUpdateEvents(updates, deskByN) {
    var out = [];
    (updates || []).forEach(function (u) {
      (u.items || []).forEach(function (item) {
        var m = /^#(\d+)\s+(.+?):\s+(.*?)\.?$/.exec(String(item));
        if (!m) return;
        var st = deskByN[Number(m[1])];
        if (!st) return;
        m[3].split(/;\s*/).forEach(function (part) {
          var p = /^(bought|sold)\s+(.+)$/i.exec(part.trim());
          if (!p) return;
          var symbols = p[2].split(/\s*,\s*/).map(function (x) { return x.trim(); }).filter(Boolean);
          if (!symbols.length) return;
          var buy = p[1].toLowerCase() === "bought";
          out.push({
            id: st.key + ":" + (buy ? "bought" : "sold") + ":" + u.date + ":log",
            kind: buy ? "bought" : "sold",
            label: buy ? "Bought" : "Sold",
            tone: "neutral",
            day: u.date,
            ms: dayMs(u.date),
            stratKey: st.key,
            stratId: st.id,
            stratName: st.name,
            family: st.family,
            symbols: symbols,
            fills: symbols.length,
            pnl: null, pnlPct: null, partial: false, rawSides: [], entryId: null,
            href: withParams(st.href, { view: "trades" }),
            source: "update-log"
          });
        });
      });
    });
    return out;
  }

  /* ---------- assembling everything ---------- */

  function build(input) {
    input = input || {};
    var sift = input.sift, neo = input.neo, copy = input.copy;
    var ctx = { ref: null };
    var list = [];
    var deskByN = {};
    ((sift && sift.strategies) || []).forEach(function (s) {
      var st = normalizeDesk(s, { ctx: ctx });
      deskByN[s.n] = st;
      list.push(st);
    });
    ((neo && neo.strategies) || []).forEach(function (s) {
      if (isExcludedFromRankings(s)) return;
      list.push(normalizeNeo(s, { ctx: ctx, source: "new" }));
    });
    ((copy && copy.bots) || []).forEach(function (s) {
      list.push(normalizeNeo(s, { ctx: ctx, source: "copy" }));
    });
    var newest = null;
    list.forEach(function (st) { if (st.lastMarkDay && (!newest || st.lastMarkDay > newest)) newest = st.lastMarkDay; });
    ctx.ref = newest;
    list.forEach(function (st) { if (!st.planned) finalize(st, ctx); });

    var logEvents = parseUpdateEvents((sift && sift.updates) || [], deskByN);
    logEvents.forEach(function (ev) { deskByN[Number(ev.stratKey.slice(5))].events.push(ev); });

    list.forEach(function (st) {
      st.events.sort(compareEvents);
      st.lastEventDay = st.events.length ? st.events[0].day : null;
    });
    return list.filter(function (st) { return !st.excluded; });
  }

  var KIND_RANK = { closed: 0, pending: 1, sold: 2, bought: 3, fill: 4, waiting: 5 };
  function compareEvents(a, b) {
    if (a.day !== b.day) return a.day < b.day ? 1 : -1;
    if (KIND_RANK[a.kind] !== KIND_RANK[b.kind]) return KIND_RANK[a.kind] - KIND_RANK[b.kind];
    if (a.stratId !== b.stratId) return String(a.stratId).localeCompare(String(b.stratId));
    return (b.ms || 0) - (a.ms || 0);
  }

  /* Latest paper activity: newest first, closes and plain fills kept distinct, both families present when they have events. */
  function activityFeed(list, opts) {
    opts = opts || {};
    var n = opts.n || 6;
    var minPerFamily = opts.minPerFamily == null ? 2 : opts.minPerFamily;
    var all = [];
    list.forEach(function (st) { if (!st.stale || opts.includeStale) all.push.apply(all, st.events); });
    all.push.apply(all, stateEvents(list));
    if (all.length < Math.min(n, 3)) all.push.apply(all, stateEvents(list, { waiting: true }).filter(function (e) { return e.kind === "waiting"; }).slice(0, 3));
    all.sort(compareEvents);
    var picked = all.slice(0, n);
    function count(fam) { return picked.filter(function (e) { return e.family === fam; }).length; }
    ["stocks", "crypto"].forEach(function (fam) {
      var extras = all.filter(function (e) { return e.family === fam && picked.indexOf(e) < 0; }).slice(0, Math.max(0, minPerFamily - count(fam)));
      extras.forEach(function (e) {
        var drop = -1;
        for (var i = picked.length - 1; i >= 0; i--) {
          if (picked[i].family !== fam && count(picked[i].family) > minPerFamily) { drop = i; break; }
        }
        if (drop >= 0) picked.splice(drop, 1);
        if (drop >= 0 || picked.length < n) picked.push(e);
      });
    });
    picked.sort(compareEvents);
    return picked;
  }

  /* Pending orders and "Waiting for a signal" come from each strategy's recorded state, dated by its last mark. */
  function stateEvents(list, opts) {
    opts = opts || {};
    var out = [];
    list.forEach(function (st) {
      if (st.stale || st.notStarted || st.planned || !st.lastMarkDay) return;
      var base = { tone: "neutral", day: st.lastMarkDay, ms: dayMs(st.lastMarkDay), stratKey: st.key, stratId: st.id, stratName: st.name, family: st.family,
        symbols: [], fills: 0, pnl: null, pnlPct: null, href: st.href, source: "state", fillRefs: [] };
      if (st.position.pending) {
        out.push(Object.assign({ id: st.key + ":pending", kind: "pending", label: "Pending order", detail: st.position.pending }, base));
      } else if (opts.waiting && st.position.waiting) {
        out.push(Object.assign({ id: st.key + ":waiting", kind: "waiting", label: "Waiting for a signal", detail: "In cash at the " + st.lastMarkDay + " mark." }, base));
      }
    });
    return out;
  }

  /* Strategy to watch: newest recorded activity, then closed trades, then fills. Never return, never a timestamp alone. */
  function pickWatch(list) {
    var cands = list.filter(function (st) {
      return !st.planned && !st.notStarted && !st.stale && !st.viral && !st.excluded && st.events.length;
    });
    if (cands.length) {
      var scored = cands.map(function (st) {
        var latest = st.events[0].day;
        var onLatest = st.events.filter(function (e) { return e.day === latest; });
        return {
          st: st, latest: latest,
          closes: onLatest.filter(function (e) { return e.kind === "closed"; }).length,
          fills: onLatest.reduce(function (a, e) { return a + (e.fills || 1); }, 0),
          withLedger: st.ledger ? 1 : 0
        };
      }).sort(function (a, b) {
        if (a.latest !== b.latest) return a.latest < b.latest ? 1 : -1;
        if (a.closes !== b.closes) return b.closes - a.closes;
        if (a.withLedger !== b.withLedger) return b.withLedger - a.withLedger;
        if (a.fills !== b.fills) return b.fills - a.fills;
        return String(a.st.id).localeCompare(String(b.st.id));
      });
      var top = scored[0];
      var latestEvents = top.st.events.filter(function (e) { return e.day === top.latest; });
      return { st: top.st, basis: "activity", day: top.latest, events: latestEvents, reason: watchReason(top.st, top.latest, latestEvents) };
    }
    var fresh = list.filter(function (st) { return !st.planned && !st.notStarted && !st.stale && !st.viral && !st.excluded && st.start; })
      .sort(function (a, b) { return (a.start < b.start ? 1 : a.start > b.start ? -1 : 0) || String(a.id).localeCompare(String(b.id)); });
    if (!fresh.length) return null;
    return { st: fresh[0], basis: "newest", day: fresh[0].start, events: [], reason: "Featured because it is the newest experiment (started " + plainDay(fresh[0].start) + ") and has no recorded fills yet. Not a ranking." };
  }

  function listPhrase(items) {
    if (items.length <= 1) return items[0] || "";
    return items.slice(0, -1).join(", ") + " and " + items[items.length - 1];
  }
  function watchReason(st, day, events) {
    var parts = [];
    var closes = events.filter(function (e) { return e.kind === "closed"; }).length;
    var buys = events.filter(function (e) { return e.kind === "bought"; });
    var sells = events.filter(function (e) { return e.kind === "sold"; });
    if (closes) parts.push("closed " + closes + " position" + (closes === 1 ? "" : "s"));
    if (sells.length) parts.push("sold " + listPhrase(sells.reduce(function (a, e) { return a.concat(e.symbols); }, []).slice(0, 4)));
    if (buys.length) parts.push("bought " + listPhrase(buys.reduce(function (a, e) { return a.concat(e.symbols); }, []).slice(0, 4)));
    return "Featured for its newest recorded paper activity (" + plainDay(day) + "): " + (parts.join(", ") || "recorded fills") + ". Chosen by activity, not by return.";
  }

  /* ---------- Forward results highlight ---------- */

  function forwardResultsChecks(st, minClosed) {
    var closedKnown = st.closed && st.closed.count != null;
    return [
      { key: "days", label: "12 months of forward marks", ok: st.days != null && st.days >= EVIDENCE_DAYS, detail: (st.days == null ? "not reported" : st.days + " of " + EVIDENCE_DAYS + " days") },
      { key: "closed", label: minClosed + " or more closed trades", ok: closedKnown && st.closed.count >= minClosed, detail: closedKnown ? st.closed.count + " closed" : "not reported" },
      { key: "return", label: "Positive forward return", ok: isNum(st.ret) && st.ret > 0, detail: isNum(st.ret) ? "return recorded" : "not reported" },
      { key: "bench", label: "Beats its matching benchmark", ok: isNum(st.ret) && isNum(st.benchRet) && st.benchMatches !== false && st.ret > st.benchRet, detail: isNum(st.benchRet) ? "benchmark recorded" : "not reported" },
      { key: "dd", label: "No forward drawdown breach", ok: isNum(st.maxDd) && !st.breach.forward && !st.breach.halted, detail: isNum(st.maxDd) ? "max drawdown recorded" : "not reported" },
      { key: "fresh", label: "Mark is current", ok: !st.stale && !st.planned && !st.notStarted, detail: st.stale ? "stale" : "current" }
    ];
  }

  function forwardResults(list, opts) {
    opts = opts || {};
    var minClosed = opts.minClosed != null ? opts.minClosed : configValue("FORWARD_RESULTS_MIN_CLOSED_TRADES", DEFAULT_MIN_CLOSED);
    var eligible = list.filter(function (st) { return !st.excluded && !st.viral && !st.planned && !st.notStarted && st.source !== "lab"; });
    var qualifiers = eligible.filter(function (st) {
      return forwardResultsChecks(st, minClosed).every(function (c) { return c.ok; });
    });
    var longest = eligible.filter(function (st) { return st.days != null; }).sort(function (a, b) { return b.days - a.days; })[0] || null;
    return { qualifiers: qualifiers, minClosed: minClosed, minDays: EVIDENCE_DAYS, longestDays: longest ? longest.days : null, longest: longest, eligible: eligible.length };
  }

  /* ---------- directory + home selection ---------- */

  function activityOrder(a, b) {
    var ad = a.lastEventDay || "", bd = b.lastEventDay || "";
    if (ad !== bd) return ad < bd ? 1 : -1;
    var as = a.start || "", bs = b.start || "";
    if (as !== bs) return as < bs ? 1 : -1;
    return String(a.id).localeCompare(String(b.id));
  }

  function returnOrder(a, b) {
    var av = isNum(a.ret) ? a.ret : null;
    var bv = isNum(b.ret) ? b.ret : null;
    if (av == null && bv == null) return activityOrder(a, b);
    if (av == null) return 1;
    if (bv == null) return -1;
    if (bv !== av) return bv - av;
    return activityOrder(a, b);
  }

  /* Forward-test scan: gains and losses, ordered by forward return high→low.
     Stocks filter keeps copy bots visible; the All scan stays desk + neo only. */
  function homeSelection(list, filter, n) {
    n = n || 6;
    var live = list.filter(function (st) {
      return !st.planned && !st.notStarted && !st.viral && !st.excluded;
    });
    if (filter === "stocks") {
      var copies = live.filter(function (st) { return st.source === "copy"; }).sort(returnOrder);
      var stocks = live.filter(function (st) { return st.family === "stocks" && st.source !== "copy"; }).sort(returnOrder);
      var stockSlots = Math.max(0, n - copies.length);
      return stocks.slice(0, stockSlots).concat(copies).sort(returnOrder);
    }
    if (filter === "crypto") {
      return live.filter(function (st) { return st.family === "crypto"; }).sort(returnOrder).slice(0, n);
    }
    return live.filter(function (st) { return st.source !== "copy"; }).sort(returnOrder).slice(0, n);
  }

  /* Strategies with a recorded equity path and a matching benchmark on the same dates. */
  function chartableStrategies(list) {
    return (list || []).filter(function (st) {
      return !st.excluded && !st.planned && !st.notStarted &&
        st.benchMatches && st.curve && st.curve.length >= 2 && st.benchCurve && st.benchCurve.length >= 2;
    }).slice().sort(function (a, b) {
      if ((b.days || 0) !== (a.days || 0)) return (b.days || 0) - (a.days || 0);
      if (isNum(a.ret) && isNum(b.ret) && a.ret !== b.ret) return b.ret - a.ret;
      return String(a.id).localeCompare(String(b.id));
    });
  }

  function pickDefaultChart(list) {
    var chartable = chartableStrategies(list);
    if (!chartable.length) return null;
    var preferred = chartable.filter(function (st) { return !st.viral && isNum(st.ret) && st.ret >= 0; });
    return (preferred[0] || chartable[0]) || null;
  }

  function latestMarkDay(list) {
    var newest = null;
    (list || []).forEach(function (st) {
      if (st.lastMarkDay && (!newest || st.lastMarkDay > newest)) newest = st.lastMarkDay;
    });
    return newest;
  }

  var api = {
    CAPITAL: CAPITAL, STALE_DAYS: STALE_DAYS, DD_LIMIT: DD_LIMIT, EARLY_DAYS: EARLY_DAYS, EVIDENCE_DAYS: EVIDENCE_DAYS, DEFAULT_MIN_CLOSED: DEFAULT_MIN_CLOSED,
    build: build,
    normalizeDesk: normalizeDesk,
    normalizeNeo: normalizeNeo,
    normalizeLab: normalizeLab,
    buildLedger: buildLedger,
    closeLabel: closeLabel,
    parseUpdateEvents: parseUpdateEvents,
    activityFeed: activityFeed,
    stateEvents: stateEvents,
    pickWatch: pickWatch,
    forwardResults: forwardResults,
    forwardResultsChecks: forwardResultsChecks,
    homeSelection: homeSelection,
    returnOrder: returnOrder,
    activityOrder: activityOrder,
    chartableStrategies: chartableStrategies,
    pickDefaultChart: pickDefaultChart,
    latestMarkDay: latestMarkDay,
    activityOrder: activityOrder,
    evidenceStage: evidenceStage,
    benchNames: benchNames,
    maxDrawdown: maxDrawdown,
    daysBetween: daysBetween,
    dayOf: dayOf,
    withParams: withParams,
    oneLine: oneLine
  };
  global.SiftLab = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
