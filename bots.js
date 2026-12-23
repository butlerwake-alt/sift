/* Paper Bots — list + factsheet detail from new_experiments_data.js (presentation only). */
(function () {
  "use strict";
  // Some experiment ids are internal references; show the strategy name only for those.
  function shownId(id) { return /^AD-\d/i.test(String(id || "")) ? "" : (id || ""); }

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function displayName(s) { return (s && (s.display_name || s.name)) || ""; }
  function nameWithId(s) {
    var id = s && shownId(s.id);
    return esc(displayName(s)) + (id ? ' <span class="strat-id">' + esc(id) + "</span>" : "");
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
    if (v == null || !isFinite(v)) return "flat";
    if (v > 0.0005) return "up";
    if (v < -0.0005) return "down";
    return "flat";
  }
  function param(name) {
    try { return new URLSearchParams(location.search).get(name); } catch (e) { return null; }
  }
  function statusClass(status) {
    var s = String(status || "");
    if (/\bhalt/i.test(s)) return "status-halt";
    if (s === "Data stale") return "status-stale";
    if (s === "In cash") return "status-cash";
    if (s === "No signal") return "status-nosignal";
    if (s === "Awaiting first mark") return "status-await";
    return "status-live";
  }
  function spark(curve) {
    var values = (curve || []).map(function (p) { return p.equity; }).filter(isFinite);
    if (values.length < 2) return '<span class="spark-empty">Awaiting marks</span>';
    var min = Math.min.apply(null, values), max = Math.max.apply(null, values), span = max - min || 1;
    var w = 220, h = 48;
    var pts = values.map(function (v, i) {
      var x = (i / (values.length - 1)) * w;
      var y = (h - 3) - ((v - min) / span) * (h - 6);
      return x.toFixed(1) + "," + y.toFixed(1);
    }).join(" ");
    var t = tone(values[values.length - 1] / values[0] - 1);
    return '<svg class="path-spark tone-' + t + '" viewBox="0 0 ' + w + " " + h + '" width="' + w + '" height="' + h + '" aria-hidden="true"><polyline fill="none" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round" points="' + pts + '"/></svg>';
  }
  function viralBadge(s) {
    if (s.viral_claim_check || s.badge === "Viral-claim check") {
      return '<span class="viral-claim">Viral-claim check</span>';
    }
    if (s.viral_prompt_check) {
      return '<span class="viral-claim">Viral-prompt check</span>';
    }
    return "";
  }
  function familyChip(s) {
    var fam = (window.SiftFactsheet && SiftFactsheet.familyOf(s)) || s.family || s.category || "Bot Strategy";
    var cls = fam === "Stock Strategy" ? "family-stock" : fam.indexOf("Meme") >= 0 ? "family-meme" : "family-bot";
    return '<span class="family-badge ' + cls + '">' + esc(fam) + "</span>";
  }

  function botCard(s) {
    var ret = s.return;
    var benchGap = s.benchmark_return == null || ret == null ? null : ret - s.benchmark_return;
    var gapPts = benchGap == null ? null : benchGap * 100;
    var ddBadge = (window.SiftFactsheet && SiftFactsheet.ddBadgeFromStrategy)
      ? SiftFactsheet.ddBadgeFromStrategy(s)
      : (s.over_10pct_dd ? '<span class="dd-breach">Over 10% DD limit</span>' : "");
    var histNote = (window.SiftFactsheet && SiftFactsheet.historicalDdWarning)
      ? SiftFactsheet.historicalDdWarning(s)
      : "";
    var vBadge = viralBadge(s);
    var claims = s.claims_vs_reality
      ? '<p class="meta"><strong>Claims vs reality:</strong> ' + esc(s.claims_vs_reality) + "</p>"
      : "";
    var note = s.note ? '<p class="meta">' + esc(s.note) + "</p>" : "";
    var benchLabel = s.benchmark_key
      ? String(s.benchmark_key).replace(/^benchmark_/, "").replace(/_/g, " ").toUpperCase()
      : "Benchmark";
    var exposure = s.exposure == null
      ? "Not reported"
      : (s.exposure < 0.005 || /cash/i.test(String(s.status || ""))
        ? "In cash"
        : (s.exposure * 100).toFixed(1) + "%");
    var ptsText = gapPts == null
      ? "Not reported"
      : ((gapPts > 0.00005 ? "+" : gapPts < -0.00005 ? "−" : "") + Math.abs(gapPts).toFixed(2) + " pts");
    return '<article class="bot-card" id="' + esc(s.id) + '">' +
      '<div class="bot-card-top">' + familyChip(s) + vBadge + '<span class="exp-label">' + esc(s.experiment_label || "New experiment") + "</span></div>" +
      "<h2><a href=\"bots.html?id=" + encodeURIComponent(s.id) + "\">" + nameWithId(s) + "</a></h2>" +
      '<p class="bot-status ' + statusClass(s.status) + '">' + esc(s.status || "Not reported") + "</p>" +
      '<p class="bot-ret tone-' + tone(ret) + '">' + money(s.equity) + " <small>(" + pct(ret) + " forward)</small> " + ddBadge + "</p>" +
      spark(s.equity_curve) +
      histNote +
      claims +
      note +
      '<p class="meta">Forward ledger</p>' +
      '<dl class="bot-facts">' +
      "<div><dt>Days tracked</dt><dd>" + (s.days_running == null ? "Not reported" : s.days_running) + "</dd></div>" +
      "<div><dt>Exposure</dt><dd>" + esc(exposure) + "</dd></div>" +
      "<div><dt>Vs bench</dt><dd class=\"tone-" + tone(benchGap) + "\">" + esc(ptsText) + "</dd></div>" +
      "<div><dt>" + esc(benchLabel) + " (matching)</dt><dd>" + pct(s.benchmark_return) + "</dd></div>" +
      "<div><dt>Forward max DD</dt><dd>" + pct(s.max_drawdown) + "</dd></div>" +
      "<div><dt>Last mark</dt><dd>" + esc((typeof window.prettyEtStamp === "function" ? window.prettyEtStamp(s.last_data_update || s.as_of) : (s.last_data_update || s.as_of)) || "Not reported") + "</dd></div>" +
      "<div><dt>Forward fills</dt><dd>" + (s.forward_trades == null ? "Not reported" : s.forward_trades) + "</dd></div>" +
      "</dl>" +
      (s.days_running != null && s.days_running < 90 ? '<p class="meta early-flag">Too early to tell</p>' : "") +
      '<p class="meta"><a href="bots.html?id=' + encodeURIComponent(s.id) + '">Open factsheet →</a></p>' +
      "</article>";
  }

  function deskCard(desk) {
    return '<article class="bot-card bot-card-existing">' +
      '<div class="bot-card-top"><span class="chip chip-existing">Desk Paper Bot (existing)</span></div>' +
      "<h2>" + nameWithId(desk) + "</h2>" +
      "<p class=\"meta\">" + esc(desk.experiment_label) + "</p>" +
      "<p>" + esc(desk.note) + "</p>" +
      "<p class=\"meta\">Available on this host: " + (desk.available ? "yes" : "no") + ". Excluded from rankings: yes (" + esc(desk.reason_excluded) + ").</p>" +
      "</article>";
  }

  function hideIndexSections(hide) {
    [
      "bots-index-chrome",
      "bots-index-title",
      "bots-lede",
      "bots-eyebrow",
      "viral-prompt-note",
      "bots-stamp",
      "strategy-directory",
      "crypto-paper-lab",
      "fm-copy-bots",
      "bots-rows-panel",
      "momentum-shield-card",
      "more-directory",
      "more-fm-copy",
      "more-crypto-lab"
    ].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.hidden = !!hide;
    });
    document.querySelectorAll(".bot-grid[aria-label='Crypto lab strategy rules']").forEach(function (el) {
      el.hidden = !!hide;
    });
    var h2s = document.querySelectorAll("main h2");
    h2s.forEach(function (h) {
      if (/Existing paper bots/i.test(h.textContent || "")) h.hidden = !!hide;
    });
  }

  var copyDocPromise = null;
  function loadCopyDoc() {
    if (!copyDocPromise) {
      copyDocPromise = fetch("data/follow_money_bots.json", { cache: "no-cache" })
        .then(function (r) { if (!r.ok) throw new Error("missing"); return r.json(); })
        .catch(function () { return null; });
    }
    return copyDocPromise;
  }

  /* Directory: desk strategies, paper bots and copy bots in one layout. */
  function renderDirectory(mount, board) {
    var UI = window.SiftLabUI, LAB = window.SiftLab;
    if (!UI || !LAB) {
      mount.className = "bot-grid";
      mount.innerHTML = (board.strategies || []).map(botCard).join("");
      return;
    }
    var excluded = document.getElementById("dir-excluded");
    if (excluded) excluded.innerHTML = board.desk_bot_existing ? deskCard(board.desk_bot_existing) : "";
    loadCopyDoc().then(function (copy) {
      var list = LAB.build({ sift: typeof SIFT !== "undefined" ? SIFT : null, neo: board, copy: copy });
      UI.mountDirectory(mount, list, { controls: document.getElementById("dir-controls"), summary: document.getElementById("dir-summary") });
    });
  }

  var fmBotsStarted = false;
  function renderFmCopyBots() {
    var mount = document.getElementById("fm-bots-mount");
    if (!mount) return;
    if (fmBotsStarted) return;
    fmBotsStarted = true;
    fetch("data/follow_money_bots.json", { cache: "no-cache" })
      .then(function (r) {
        if (!r.ok) throw new Error("missing");
        return r.json();
      })
      .then(function (doc) {
        var bots = doc.bots || [];
        if (window.SiftFresh) {
          var fresh = document.getElementById("fm-bots-fresh");
          if (fresh) fresh.innerHTML = window.SiftFresh.badge(doc.as_of);
        }
        if (!bots.length) {
          mount.innerHTML = "<p class=\"meta\">No Follow the Money copy bots published yet.</p>";
          return;
        }
        if (window.SiftCards) {
          mount.className = "fm-bot-grid";
          mount.innerHTML = bots.map(function (b) { return window.SiftCards.fmBotCard(b); }).join("");
          window.SiftCards.activateLazy(mount);
          return;
        }
        mount.innerHTML = bots.map(botCard).join("");
      })
      .catch(function () {
        mount.innerHTML = "<p class=\"meta\">Follow the Money copy bots could not be loaded.</p>";
      });
  }

  function renderDetail(s) {
    var mount = document.getElementById("bots-mount");
    hideIndexSections(true);
    mount.className = "bot-detail-mount";
    mount.innerHTML = '<p><a class="back" href="bots.html">← All paper bots</a></p><div id="factsheet-mount"></div>';
    var FS = window.SiftFactsheet;
    if (!FS) {
      mount.innerHTML += "<p>Factsheet module failed to load.</p>";
      return;
    }
    FS.render(document.getElementById("factsheet-mount"), FS.fromNewExperiment(s));
    document.title = displayName(s) + " · Paper Bots · SIFT";
  }

  function renderLabFactsheet() {
    var lab = param("lab");
    var pair = param("pair") || "BTC-USD";
    if (!lab) return false;
    hideIndexSections(true);
    var mount = document.getElementById("bots-mount");
    mount.className = "bot-detail-mount";
    mount.innerHTML = '<p><a class="back" href="bots.html">← All paper bots</a></p><div id="factsheet-mount"><p class="meta">Loading lab factsheet…</p></div>';
    document.title = lab + " · BTC/ETH lab · SIFT";
    import("./crypto-paper.mjs").then(function (mod) {
      var strategies = mod.strategies || [];
      var s = strategies.filter(function (x) { return x.name === lab || x.display_name === lab; })[0];
      var FS = window.SiftFactsheet;
      var host = document.getElementById("factsheet-mount");
      if (!s || !FS) {
        host.innerHTML = "<p>Unknown lab strategy.</p>";
        return;
      }
      fetch("data/crypto-paper/" + encodeURIComponent(pair) + ".csv")
        .then(function (r) { if (!r.ok) throw new Error("csv"); return r.text(); })
        .then(function (csv) {
          var rows = mod.parseSnapshot(csv);
          var result = mod.simulate(rows, "2021-01-01", s.target, s.allocation);
          FS.render(host, FS.fromCryptoLab(s, pair, result, "historical", { status: "Checking for completed forward candles…" }));
          return mod.forwardReplay(pair, rows, s.target, s).then(function (fwd) {
            var active = host.querySelector('[data-fs-tab][aria-selected="true"]');
            var root = FS.render(host, FS.fromCryptoLab(s, pair, result, "historical", fwd));
            if (active && root && root.__activate) root.__activate(active.getAttribute("data-fs-tab"), false);
          });
        })
        .catch(function () {
          FS.render(host, FS.fromCryptoLab(s, pair, null, "historical"));
        });
    }).catch(function () {
      document.getElementById("factsheet-mount").innerHTML = "<p>Could not load crypto lab module.</p>";
    });
    return true;
  }


  /* Terminal list: one collapsible row per ranked strategy (same rows and labels as the
     scoreboard, from SiftScore.collect), with a short takeaway box on top. */
  var termRows = [], termLimit = 12, termExpanded = false, termLabel = "";
  function paintTerminalRows() {
    var host = document.getElementById("bots-rows");
    if (!host || !window.TV) return;
    var all = TV.decorate(termRows);
    var qn = document.getElementById("bots-q"), sn = document.getElementById("bots-sort");
    var q = qn ? qn.value.trim().toLowerCase() : "", sort = sn ? sn.value : "sharpe";
    var rows = all.filter(function (r) {
      if (termLabel && r.label !== termLabel) return false;
      return !q || (r.cleanName + " " + (r.category || "") + " " + (r.family || "")).toLowerCase().indexOf(q) >= 0;
    });
    if (sort === "ret") rows.sort(function (a, b) { return (b.ret == null ? -999 : b.ret) - (a.ret == null ? -999 : a.ret); });
    else if (sort === "days") rows.sort(function (a, b) { return (b.days == null ? -1 : b.days) - (a.days == null ? -1 : a.days); });
    else if (sort === "dd") rows.sort(function (a, b) { return (b.maxDd == null ? -9 : b.maxDd) - (a.maxDd == null ? -9 : a.maxDd); });
    else rows.sort(TV.sortSharpe);
    var shown = termExpanded ? rows : rows.slice(0, termLimit);
    host.innerHTML = (shown.map(function (r, i) { return TV.row(r, i); }).join("") || '<p class="tv-note">No strategies match.</p>') +
      (rows.length > termLimit ? '<button type="button" class="tv-showall" id="bots-showall">' + (termExpanded ? "Show top " + termLimit + " only" : "Show all " + rows.length + " strategies") + "</button>" : "");
    var more = document.getElementById("bots-showall");
    if (more) more.addEventListener("click", function () { termExpanded = !termExpanded; paintTerminalRows(); });
    var cnt = document.getElementById("bots-count");
    if (cnt) cnt.textContent = "· " + rows.length + " of " + all.length;
    paintTerminalKey(all);
  }
  function paintTerminalKey(all) {
    var key = document.getElementById("bots-key");
    if (!key || !window.TV) return;
    var E = TV.esc;
    var ranked = all.filter(function (r) { return r.ret != null && r.id !== "memescan-v2"; });
    if (!ranked.length) return;
    var elig = ranked.filter(function (r) { return r.label === "eligible"; }).length;
    var neo = (window.NEW_EXPERIMENTS && NEW_EXPERIMENTS.strategies) || [];
    var inv = neo.filter(function (x) { return /invested/i.test(x.status || ""); }).length;
    var cash = neo.filter(function (x) { return /cash/i.test(x.status || ""); }).length;
    var byR = ranked.slice().sort(function (a, b) { return b.ret - a.ret; });
    var early = ranked.filter(function (r) { return r.early; }).length;
    loadCopyDoc().then(function (copy) {
      var nCopy = copy && copy.bots ? copy.bots.length : 0;
      key.innerHTML = "<h2>Key takeaways</h2><ul>" +
        "<li><b>" + ranked.length + " forward paper strategies</b>: " + elig + " within the drawdown limit, " + (ranked.length - elig) + " with a recorded breach. " + early + " of " + ranked.length + " are under 90 days old, so none is proven.</li>" +
        "<li>New experiments: <b>" + inv + "</b> invested, <b>" + cash + "</b> in cash. Highest return so far: <b>" + E(byR[0].cleanName) + "</b> " + TV.pct(byR[0].ret) + "; lowest: <b>" + E(byR[byR.length - 1].cleanName) + "</b> " + TV.pct(byR[byR.length - 1].ret) + ".</li>" +
        (nCopy ? "<li>" + nCopy + " Follow the Money copy bots and the BTC/ETH paper lab are in the sections below the list.</li>" : "") +
        "</ul>";
    });
  }
  var termBound = false;
  function renderMomentumShieldCard(board) {
    var host = document.getElementById("ms-card-body");
    if (!host) return;
    var s = ((board && board.strategies) || []).filter(function (x) { return x.id === "MSH-V1"; })[0];
    if (!s) {
      host.innerHTML = "<p class=\"tv-note\">Momentum Shield is not in the current paper board.</p>";
      return;
    }
    host.innerHTML =
      '<p><span class="chip chip-new">Experimental</span> Copy trading disabled.</p>' +
      '<dl class="bot-facts">' +
      "<div><dt>Forward return</dt><dd>" + pct(s.return) + "</dd></div>" +
      "<div><dt>Account balance</dt><dd>" + money(s.equity) + "</dd></div>" +
      "<div><dt>Market mode</dt><dd>" + esc(s.market_mode || "Not reported") + "</dd></div>" +
      "<div><dt>Strategy status</dt><dd>" + esc(s.status || "Not reported") + "</dd></div>" +
      "</dl>" +
      '<p class="meta"><a href="momentum-shield.html">Open Momentum Shield detail page →</a></p>';
  }

  function renderTerminalRows(board) {
    if (!window.SiftScore || !window.TV || !document.getElementById("bots-rows")) return;
    termRows = SiftScore.collect(typeof SIFT !== "undefined" ? SIFT : null, board, { onUpdate: function (rows) { termRows = rows; paintTerminalRows(); } });
    paintTerminalRows();
    if (termBound) return;
    termBound = true;
    var qn = document.getElementById("bots-q"), sn = document.getElementById("bots-sort");
    if (qn) qn.addEventListener("input", paintTerminalRows);
    if (sn) sn.addEventListener("change", paintTerminalRows);
    [].forEach.call(document.querySelectorAll("#bots-label button"), function (b) {
      b.addEventListener("click", function () {
        termLabel = b.getAttribute("data-l") || "";
        [].forEach.call(document.querySelectorAll("#bots-label button"), function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
        paintTerminalRows();
      });
    });
  }
  // Open the collapsed section that holds a linked anchor (#crypto-paper-lab, #fm-copy-bots, #strategy-directory).
  function openHashSection() {
    var id = location.hash ? location.hash.slice(1).split("?")[0] : "";
    var el = id && document.getElementById(id);
    var d = el && el.closest ? el.closest("details.tv-more") : null;
    if (d && !d.open) { d.open = true; window.setTimeout(function () { el.scrollIntoView({ block: "start" }); }, 0); }
  }
  if (window.addEventListener) window.addEventListener("hashchange", openHashSection);

  function render() {
    var board = window.NEW_EXPERIMENTS;
    var mount = document.getElementById("bots-mount");
    var stamp = document.getElementById("bots-stamp");
    if (!board || !mount) {
      if (mount) mount.innerHTML = "<p>New experiment data file is missing.</p>";
      return;
    }
    if (stamp) {
      var when = (typeof window.prettyEtStamp === "function")
        ? window.prettyEtStamp(board.generated_at)
        : (board.generated_at || "");
      stamp.textContent = board.experiment_label + " · generated " + when;
    }
    var botsFresh = document.getElementById("bots-fresh");
    if (botsFresh && window.SiftFresh) botsFresh.innerHTML = window.SiftFresh.badge(board.generated_at);
    if (renderLabFactsheet()) return;
    var SECTION_HASHES = { "crypto-paper-lab": 1, "fm-copy-bots": 1, "top": 1 };
    var rawHash = location.hash ? location.hash.replace(/^#/, "").split("?")[0] : "";
    var id = param("id") || (rawHash && !SECTION_HASHES[rawHash] ? rawHash : "");
    var all = board.strategies || [];
    if (id && /^FM-COPY-/.test(id)) {
      fetch("data/follow_money_bots.json?t=" + Date.now(), { cache: "no-store" })
        .then(function (r) { if (!r.ok) throw new Error("bots"); return r.json(); })
        .then(function (doc) {
          var found = (doc.bots || []).filter(function (s) { return s.id === id; })[0];
          if (found) renderDetail(found);
          else {
            hideIndexSections(true);
            mount.className = "bot-detail-mount";
            mount.innerHTML = "<p>Unknown Follow the Money copy bot id.</p>";
          }
        })
        .catch(function () {
          hideIndexSections(true);
          mount.className = "bot-detail-mount";
          mount.innerHTML = "<p>Could not load Follow the Money copy bots.</p>";
        });
      return;
    }
    if (id === "MSH-V1") {
      location.replace("momentum-shield.html");
      return;
    }
    if (id) {
      if (id === "memescan-v2") {
        hideIndexSections(true);
        mount.className = "bot-detail-mount";
        mount.innerHTML = '<p><a class="back" href="bots.html">← All paper bots</a></p><div id="factsheet-mount"><p class="meta">Loading memescan factsheet…</p></div>';
        document.title = "Memescan Audit Book · Paper Bots · SIFT";
        fetch("memescan/data/board.json?t=" + Date.now()).then(function (r) {
          if (!r.ok) throw new Error("board");
          return r.json();
        }).then(function (board) {
          var FS = window.SiftFactsheet;
          var host = document.getElementById("factsheet-mount");
          if (!FS || !FS.fromMemescan) {
            host.innerHTML = "<p>Factsheet helper missing.</p>";
            return;
          }
          FS.render(host, FS.fromMemescan(board));
        }).catch(function () {
          var host = document.getElementById("factsheet-mount");
          if (host) host.innerHTML = "<p>Could not load memescan board.</p>";
        });
        return;
      }
      var found = all.filter(function (s) { return s.id === id; })[0];
      if (found) renderDetail(found);
      else {
        hideIndexSections(true);
        mount.className = "bot-detail-mount";
        mount.innerHTML = "<p>Unknown paper bot id.</p>";
      }
      return;
    }
    hideIndexSections(false);
    mount.className = "";
    openHashSection();
    renderTerminalRows(board);
    renderMomentumShieldCard(board);
    renderDirectory(document.getElementById("dir-mount") || mount, board);
    renderFmCopyBots();
    if (rawHash && SECTION_HASHES[rawHash]) {
      var section = document.getElementById(rawHash);
      if (section) {
        window.setTimeout(function () {
          section.scrollIntoView({ block: "start", behavior: "smooth" });
        }, 0);
      }
    }
  }

  function loadBoardThenRender() {
    if (window.NEW_EXPERIMENTS) { render(); return; }
    var hasDetail = !!(param("id") || param("lab") || (location.hash && location.hash.replace(/^#/, "").split("?")[0] && !/^(crypto-paper-lab|fm-copy-bots|top)$/.test(location.hash.replace(/^#/, "").split("?")[0])));
    if (!hasDetail) renderFmCopyBots();
    var tag = document.querySelector('script[src*="bots.js"]');
    var q = tag && tag.src.indexOf("?") >= 0 ? tag.src.slice(tag.src.indexOf("?")) : "";
    var s = document.createElement("script");
    s.src = "new_experiments_data.js" + q;
    s.async = true;
    s.onload = render;
    s.onerror = function () {
      var mount = document.getElementById("bots-mount");
      if (mount) mount.innerHTML = "<p>New experiment data file could not be loaded. Try again shortly.</p>";
    };
    document.head.appendChild(s);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", loadBoardThenRender);
  else loadBoardThenRender();
})();
