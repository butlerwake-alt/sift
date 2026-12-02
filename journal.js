/* Experiment Journal: why each experiment was picked, when its rules were frozen, backtest
   assumptions, and the dated paper result or status. Reads data/journal.json (tools/build_journal.py).
   Presentation only. Paper only. Backtests are not forward results. */
(function () {
  "use strict";

  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var root = document.getElementById("journal-root");
  var doc = null;
  var state = { group: "all", status: "all", flag: "all", q: "", open: null };

  var GROUPS = [
    { id: "all", label: "Everything" },
    { id: "desk", label: "Paper desk" },
    { id: "paper_bot", label: "Paper bots" },
    { id: "research", label: "Researched" },
    { id: "memescan", label: "Memecoin audit" }
  ];
  var STATUSES = [
    { id: "all", label: "Any status" },
    { id: "active", label: "Active" },
    { id: "ended", label: "Ended" },
    { id: "halted", label: "Halted" },
    { id: "historical", label: "Backtest only" },
    { id: "planned", label: "Planned" }
  ];
  var FLAGS = [
    { id: "all", label: "Any outcome" },
    { id: "fwd_breach", label: "Over 10% forward drawdown" },
    { id: "hist_breach", label: "Historical backtest breach" },
    { id: "failed", label: "Backtest verdict: Failed" },
    { id: "ai", label: "AI-proposed" }
  ];

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null && text !== "") n.textContent = text;
    return n;
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function fmtDate(iso) {
    if (!iso || !/^\d{4}-\d{2}-\d{2}/.test(iso)) return null;
    return MONTHS[parseInt(iso.slice(5, 7), 10) - 1] + " " + parseInt(iso.slice(8, 10), 10) + ", " + iso.slice(0, 4);
  }
  function pct(v, d) {
    if (v == null || !isFinite(v)) return null;
    var sign = v > 0.00005 ? "+" : v < -0.00005 ? "−" : "";
    return sign + Math.abs(v * 100).toLocaleString("en-US", { minimumFractionDigits: d == null ? 1 : d, maximumFractionDigits: d == null ? 1 : d }) + "%";
  }
  function tone(v) { return v == null || !isFinite(v) ? "flat" : v > 0.0005 ? "up" : v < -0.0005 ? "down" : "flat"; }
  function or(v, fallback) { return v == null || v === "" ? (fallback || "Not recorded") : v; }

  function readUrl() {
    var q = new URLSearchParams(location.search);
    ["group", "status", "flag"].forEach(function (k) { state[k] = q.get(k) || "all"; });
    state.q = q.get("q") || "";
    state.open = (location.hash || "").replace(/^#/, "") || null;
  }
  function writeUrl() {
    var q = new URLSearchParams();
    ["group", "status", "flag"].forEach(function (k) { if (state[k] !== "all") q.set(k, state[k]); });
    if (state.q) q.set("q", state.q);
    var qs = q.toString();
    var url = location.pathname + (qs ? "?" + qs : "") + (state.open ? "#" + state.open : "");
    if (url !== location.pathname + location.search + location.hash) history.replaceState(null, "", url);
  }

  function matches(e) {
    if (state.group !== "all" && e.kind !== state.group) return false;
    if (state.status !== "all" && e.status !== state.status) return false;
    if (state.flag === "ai") { if (!e.ai_proposed) return false; }
    else if (state.flag !== "all" && !(e.flags || []).some(function (f) { return f.id === state.flag; })) return false;
    if (state.q) {
      var hay = [e.name, e.full_name, e.id, e.category, e.why].join(" ").toLowerCase();
      if (hay.indexOf(state.q.toLowerCase()) < 0) return false;
    }
    return true;
  }

  function segment(label, options, key) {
    var wrap = el("div", "fm-seg");
    wrap.setAttribute("role", "group");
    wrap.setAttribute("aria-label", label);
    wrap.append(el("span", "fm-seg-label", label));
    options.forEach(function (o) {
      var b = el("button", "fm-seg-btn", o.label);
      b.type = "button";
      b.setAttribute("aria-pressed", state[key] === o.id ? "true" : "false");
      b.addEventListener("click", function () { state[key] = o.id; render(); });
      wrap.append(b);
    });
    return wrap;
  }

  function chip(text, cls) { return el("span", "chip " + cls, text); }

  function statusChip(e) {
    var map = { active: ["Active", "chip-daily"], ended: ["Ended", "chip-stale"], halted: ["Halted", "chip-aggr"], historical: ["Backtest only", "chip-hybrid"], planned: ["Planned", "chip-sector"], stale: ["Stale data", "chip-stale"] };
    var m = map[e.status] || [e.status, "chip-sector"];
    return chip(m[0], m[1]);
  }

  function resultLine(e) {
    var p = e.paper;
    if (!p) return e.status_note || "No forward paper record.";
    var bits = [];
    if (p.return != null) bits.push("Forward " + pct(p.return, 2) + (p.benchmark_return != null ? " vs " + (p.benchmark_label || "benchmark") + " " + pct(p.benchmark_return, 2) : ""));
    if (p.max_drawdown != null) bits.push("max drawdown " + pct(p.max_drawdown, 2));
    if (p.marks != null && e.kind !== "memescan") bits.push(p.marks + " marks");
    var head = bits.join(" · ") || "No result recorded";
    return head + (p.as_of ? " · as of " + fmtDate(p.as_of) : "") + (p.stale ? " · data stale" : "");
  }

  function dl(pairs) {
    var d = el("dl", "jr-facts");
    pairs.forEach(function (pair) {
      var wrap = el("div");
      wrap.append(el("dt", "", pair[0]));
      var dd = el("dd");
      if (pair[1] instanceof Node) dd.append(pair[1]);
      else dd.textContent = pair[1];
      wrap.append(dd);
      d.append(wrap);
    });
    return d;
  }

  function entryNode(e) {
    var det = el("details", "jr-entry");
    det.id = e.id;
    if (state.open === e.id) det.open = true;
    var sum = el("summary", "jr-sum");
    var title = el("span", "jr-title");
    title.append(el("strong", "", e.name));
    title.append(el("span", "strat-id", e.id));
    sum.append(title);
    var chips = el("span", "jr-chips");
    chips.append(chip(e.group.replace(/ \(.*\)/, ""), "chip-sector"));
    chips.append(statusChip(e));
    (e.flags || []).forEach(function (f) { chips.append(chip(f.label, f.tone === "down" ? "chip-aggr" : "chip-stale")); });
    if (e.ai_proposed) chips.append(chip("AI-proposed", "chip-new"));
    if (e.viral_check) chips.append(chip("Viral-claim check", "chip-hybrid"));
    sum.append(chips);
    sum.append(el("span", "jr-line", "Rules frozen " + (fmtDate(e.frozen && e.frozen.date) || "date not recorded") + " · " + resultLine(e)));
    det.append(sum);

    var body = el("div", "jr-body");
    body.append(el("h3", "", "Why it was picked"));
    body.append(el("p", "", or(e.why, "No selection note is on record.")));
    if (e.why_fail) body.append(el("p", "jr-fail", "How it could fail: " + e.why_fail));
    if (e.ai_proposed) body.append(el("p", "meta", "AI-proposed label: " + e.ai_evidence));
    var facts = [];
    var originNode;
    if (e.origin && e.origin.url) {
      originNode = el("a", "", e.origin.label);
      originNode.href = e.origin.url;
      originNode.target = "_blank";
      originNode.rel = "noopener noreferrer";
    } else originNode = document.createTextNode((e.origin && e.origin.label) || "Not recorded");
    facts.push(["Where the idea came from", originNode]);
    facts.push(["Rules frozen", (fmtDate(e.frozen && e.frozen.date) || "Not recorded") + ". " + ((e.frozen && e.frozen.basis) || "")]);
    facts.push(["Category", or(e.category)]);
    body.append(dl(facts));

    body.append(el("h3", "", "Backtest assumptions"));
    var bt = e.backtest;
    if (!bt) {
      body.append(el("p", "meta", "No historical backtest is on record for this experiment."));
    } else {
      body.append(el("p", "jr-label", bt.label));
      var btFacts = [];
      if (bt.window && (bt.window[0] || bt.window[1])) btFacts.push(["Window", (fmtDate(bt.window[0]) || "?") + " to " + (fmtDate(bt.window[1]) || "?")]);
      if (bt.total_return != null) btFacts.push(["Total return", pct(bt.total_return, 0)]);
      btFacts.push(["Max drawdown", bt.max_drawdown != null ? pct(bt.max_drawdown, 1) + (bt.max_drawdown < -(doc.dd_limit || 0.1) ? " (over the 10% desk limit)" : "") : "Not recorded"]);
      body.append(dl(btFacts));
      if ((bt.assumptions || []).length) {
        var ul = el("ul", "jr-list");
        bt.assumptions.forEach(function (a) { ul.append(el("li", "", a)); });
        body.append(ul);
      } else body.append(el("p", "meta", "Assumptions are not itemized in the record."));
    }

    body.append(el("h3", "", "Dated paper result or status"));
    body.append(el("p", "jr-result", resultLine(e)));
    if (e.paper && e.paper.result_text) body.append(el("p", "meta", e.paper.result_text));
    if (e.status_note) body.append(el("p", "meta", e.status_note));
    if (e.verdict) body.append(el("p", "meta", "Backtest verdict recorded on the research page: " + e.verdict + "."));

    var foot = el("p", "jr-foot");
    var open = el("a", "btn-cta btn-cta-ghost", "Open the full page");
    open.href = e.link;
    foot.append(open);
    var anchor = el("a", "text-btn", "Link to this entry");
    anchor.href = "#" + e.id;
    foot.append(anchor);
    body.append(foot);
    if ((e.why_records || []).length) body.append(el("p", "meta", "Records: " + e.why_records.join(", ")));
    det.append(body);
    det.addEventListener("toggle", function () {
      if (det.open) { state.open = e.id; } else if (state.open === e.id) { state.open = null; }
      writeUrl();
    });
    return det;
  }

  function summaryLine() {
    var c = doc.counts || {};
    var all = doc.entries;
    var fwd = all.filter(function (e) { return (e.flags || []).some(function (f) { return f.id === "fwd_breach"; }); }).length;
    var failed = all.filter(function (e) { return (e.flags || []).some(function (f) { return f.id === "failed"; }); }).length;
    var p = el("p", "jr-summary");
    p.setAttribute("role", "status");
    p.textContent = all.length + " experiments · " + (c.active || 0) + " active · " + (c.historical || 0) + " backtest-only · " + (c.ended || 0) + " ended · " +
      (doc.halted_recorded || 0) + " halted on record · " + fwd + " over the 10% forward drawdown limit · " + failed + " with a Failed backtest verdict · " +
      (doc.ai_proposed_recorded || 0) + " recorded as AI-proposed.";
    return p;
  }

  function render() {
    writeUrl();
    clear(root);
    var head = el("header", "rp-head");
    head.append(el("p", "eyebrow", "Research trail · paper only"));
    head.append(el("h1", "", "Experiment Journal"));
    head.append(el("p", "rp-sub", "Why each experiment was picked, when its rules were frozen, what the backtest assumed, and what happened since. Failed and halted experiments stay on the list."));
    root.append(head);
    root.append(summaryLine());

    var bar = el("div", "fm-filters");
    bar.append(segment("Type", GROUPS, "group"));
    bar.append(segment("Status", STATUSES, "status"));
    bar.append(segment("Outcome", FLAGS, "flag"));
    var search = el("div", "fm-seg");
    var label = el("label", "fm-seg-label", "Find");
    label.setAttribute("for", "jr-q");
    var input = el("input", "jr-search");
    input.type = "search";
    input.id = "jr-q";
    input.placeholder = "Name, id or keyword";
    input.value = state.q;
    input.addEventListener("input", function () {
      state.q = input.value;
      renderList();
      writeUrl();
    });
    search.append(label, input);
    bar.append(search);
    root.append(bar);

    var listWrap = el("div", "jr-list-wrap");
    listWrap.id = "jr-list";
    root.append(listWrap);
    renderList();

    var notes = el("section", "rp-gaps");
    notes.append(el("h2", "", "What this journal cannot say"));
    var ul = el("ul", "");
    [
      "Desk strategies have no separate rule-freeze log. The freeze date shown is the forward start or the updates-log milestone that added the strategy.",
      "The “AI-proposed” label appears only when a source record says so. No current record does, so no entry carries it.",
      "Halted appears only for a recorded halt. No experiment has one.",
      "Forward results are short. Most books have days or weeks of marks, so they are a diary, not a verdict.",
      "Backtests are not forward results and cannot be compared with forward marks."
    ].forEach(function (t) { ul.append(el("li", "", t)); });
    notes.append(ul);
    root.append(notes);
    root.append(el("p", "disclaimer-line", doc.note));
    if (window.siftChrome && window.siftChrome.refresh) window.siftChrome.refresh();
  }

  function emptyFor() {
    var box = el("div", "fm-empty-state");
    if (state.status === "halted") {
      box.append(el("h3", "", "No experiment is halted on record"));
      box.append(el("p", "", "Halted appears only when a record says an experiment was halted. None does. Over-limit drawdowns are flagged separately and the books keep tracking."));
    } else if (state.flag === "ai") {
      box.append(el("h3", "", "No record says an experiment was AI-proposed"));
      box.append(el("p", "", "The label appears only when a source record states it. Showing it for none is the accurate answer, not a missing feature."));
    } else {
      box.append(el("h3", "", "No experiment matches these filters"));
      box.append(el("p", "", "Try a different type, status or search."));
    }
    var reset = el("button", "btn-cta btn-cta-ghost", "Clear filters");
    reset.type = "button";
    reset.addEventListener("click", function () { state = { group: "all", status: "all", flag: "all", q: "", open: null }; render(); });
    box.append(reset);
    return box;
  }

  function renderList() {
    var host = document.getElementById("jr-list");
    if (!host) return;
    clear(host);
    var rows = doc.entries.filter(matches);
    var count = el("p", "meta jr-count", "Showing " + rows.length + " of " + doc.entries.length + ". Newest rule-freeze date first.");
    count.setAttribute("role", "status");
    host.append(count);
    if (!rows.length) {
      host.append(emptyFor());
      return;
    }
    rows.forEach(function (e) { host.append(entryNode(e)); });
    if (state.open) {
      var target = document.getElementById(state.open);
      if (target) target.open = true;
    }
  }

  function start() {
    readUrl();
    var src = (document.querySelector('script[src*="journal.js"]') || {}).src || "";
    var q = src.indexOf("?") >= 0 ? src.slice(src.indexOf("?")) : "";
    fetch("data/journal.json" + q, { cache: "no-store" }).then(function (res) {
      if (!res.ok) throw new Error("HTTP " + res.status);
      return res.json();
    }).then(function (json) {
      doc = json;
      render();
      if (state.open) {
        var t = document.getElementById(state.open);
        if (t) t.scrollIntoView({ block: "start" });
      }
      window.addEventListener("hashchange", function () {
        state.open = (location.hash || "").replace(/^#/, "") || null;
        var t2 = state.open && document.getElementById(state.open);
        if (t2) { t2.open = true; t2.scrollIntoView({ block: "start" }); }
      });
    }).catch(function () {
      clear(root);
      root.append(el("p", "fm-error", "The journal data could not be loaded. Try again in a minute."));
    });
  }

  start();
})();
