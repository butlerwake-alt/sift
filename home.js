/* Homepage: "Today's biggest wins" hero, trade story cards, copy-bot showcase and stream teasers.
   Reads data/trade_stories.json, data/follow_money_bots.json, data/xrp_news.json and the paper-bot data files.
   Presentation only; every figure is a field from those files. */
(function () {
  "use strict";

  var C = window.SiftCards;
  var F = window.SiftFresh;
  if (!C) return;
  window.__siftNeoPending = true;
  var esc = C.esc;

  function $(id) { return document.getElementById(id); }
  function fetchJson(url) {
    return fetch(url, { cache: "no-cache" }).then(function (res) {
      if (!res.ok) throw new Error(url + " " + res.status);
      return res.json();
    });
  }
  function badge(host, ts) {
    var node = typeof host === "string" ? $(host) : host;
    if (node && F) node.innerHTML = F.badge(ts);
  }
  function onVisible(node, fn, margin) {
    if (!node) return;
    if (!("IntersectionObserver" in window)) { fn(); return; }
    var io = new IntersectionObserver(function (entries) {
      if (entries.some(function (e) { return e.isIntersecting; })) {
        io.disconnect();
        fn();
      }
    }, { rootMargin: margin || "400px 0px" });
    io.observe(node);
  }
  function addScript(src, done, fail) {
    var s = document.createElement("script");
    s.src = src;
    s.async = true;
    s.onload = function () { if (done) done(); };
    s.onerror = function () { if (fail) fail(); };
    document.head.appendChild(s);
  }
  function assetUrl(name) {
    var tag = document.querySelector('script[src*="home.js"]');
    var q = tag && tag.src.indexOf("?") >= 0 ? tag.src.slice(tag.src.indexOf("?")) : "";
    return name + q;
  }

  var stories = [];
  var storiesDoc = null;
  var botsDoc = null;
  var neoSettled = false;
  var storiesSettled = false;

  /* ---------- hero ---------- */
  function renderStoryTiles() {
    var host = $("winners-row");
    if (!host) return;
    var top = C.heroStories(storiesDoc, 3);
    var fresh = window.__siftFreshStories || {};
    var tiles = top.map(function (s) { return C.storyTile(s, { isNew: !!fresh[s.id] }); });
    var slot = host.querySelector(".win-bot-slot");
    host.querySelectorAll(".win-tile:not(.win-bot-slot)").forEach(function (n) { n.remove(); });
    if (!tiles.length) {
      host.insertAdjacentHTML("afterbegin", '<p class="win-empty" role="status">' +
        (storiesDoc ? "No priced wins in the last " + esc(storiesDoc.window_days || 30) + " days yet." : "Today’s trade stories could not be loaded. Try again shortly.") + "</p>");
    } else if (slot) {
      slot.insertAdjacentHTML("beforebegin", tiles.join(""));
    } else {
      host.insertAdjacentHTML("beforeend", tiles.join(""));
    }
  }

  function bestBotRow() {
    var rows = [];
    try {
      if (typeof window.leaderboardRows === "function") rows = window.leaderboardRows();
    } catch (err) { rows = []; }
    rows = rows.filter(function (r) {
      return r && r.source !== "meme" && r.pct != null && isFinite(r.pct) && r.days != null && !(r.s && r.s.stale) && r.status !== "Not started";
    }).map(function (r) {
      return { id: String(r.id), name: r.name, pct: r.pct / 100, bench: r.benchPct == null ? null : r.benchPct / 100, benchName: r.benchName, days: r.days, points: (r.points || []).map(function (p) { return p.equity; }), href: r.href, family: r.family, status: r.status };
    });
    ((botsDoc && botsDoc.bots) || []).forEach(function (b) {
      if (b.return == null || !isFinite(b.return)) return;
      rows.push({ id: b.id, name: b.display_name || b.name, pct: b.return, bench: b.benchmark_return, benchName: "SPY", days: b.days_running, points: (b.equity_curve || []).map(function (p) { return p.equity; }), href: "bots.html?id=" + encodeURIComponent(b.id), family: "Copy bot", status: b.status });
    });
    rows.sort(function (a, b) { return (b.pct - a.pct) || a.id.localeCompare(b.id); });
    return rows[0] || null;
  }

  function botTile(row) {
    var t = C.tone(row.pct);
    var gap = row.bench != null ? row.pct - row.bench : null;
    var early = row.days != null && row.days < 90 ? " · too early to tell" : "";
    return '<a class="win-tile win-bot-slot win-tile-bot tone-' + t + '" href="' + esc(row.href) + '" aria-label="' + esc("Best paper bot " + row.name + ", forward return " + C.pct(row.pct)) + '">' +
      '<span class="win-tile-top"><span class="fm-avatar fm-avatar-sm fm-avatar-bot" aria-hidden="true">BOT</span><span class="win-tile-who">' + esc(row.name) +
      "<small>Best paper bot · " + esc(row.family || "") + '</small></span><span class="win-rank" aria-hidden="true">★</span></span>' +
      '<span class="win-tile-body"><span class="win-num">' + esc(C.pct(row.pct, 1)) + '</span><span class="win-spark tone-' + t + '">' + C.sparkSvg(row.points, t) + "</span></span>" +
      '<span class="win-label">Forward paper return · ' + (row.days == null ? "" : esc(row.days) + " days") + esc(early) + "</span>" +
      '<span class="win-sub">' + (gap == null ? "No benchmark on file" : esc(row.benchName || "Benchmark") + " " + esc(C.pct(row.bench, 1)) + " · " + esc(C.pts(gap)) + " vs benchmark") + "</span></a>";
  }

  function renderBotTile() {
    var host = $("winners-row");
    if (!host) return;
    var slot = host.querySelector(".win-bot-slot");
    var row = bestBotRow();
    var html = row
      ? botTile(row)
      : '<div class="win-tile win-bot-slot win-tile-empty"><span class="win-label">Paper bot returns are not available right now.</span></div>';
    if (slot) slot.outerHTML = html;
    else host.insertAdjacentHTML("beforeend", html);
  }

  /* ---------- sections ---------- */
  function renderStoryCards() {
    var host = $("winners-mount");
    if (!host) return;
    if (!stories.length) {
      host.innerHTML = '<p class="meta">' + (storiesDoc ? "No priced wins in the last " + esc(storiesDoc.window_days || 30) + " days yet." : "Trade stories could not be loaded. Try again shortly.") + "</p>";
      return;
    }
    var fresh = window.__siftFreshStories || {};
    host.innerHTML = stories.map(function (s) { return C.storyCard(s, { isNew: !!fresh[s.id] }); }).join("");
    C.activateLazy(host);
  }

  function renderCopyBots() {
    var host = $("copy-bots-mount");
    if (!host) return;
    var bots = (botsDoc && botsDoc.bots) || [];
    if (!bots.length) {
      host.innerHTML = '<p class="meta">' + (botsDoc ? "No copy bots published yet." : "Copy bots could not be loaded. Try again shortly.") + "</p>";
      return;
    }
    host.innerHTML = bots.map(function (b) { return C.fmBotCard(b); }).join("");
    C.activateLazy(host);
  }

  function renderStreams() {
    var host = $("streams-mount");
    if (!host) return;
    var memeFresh = host.querySelector("[data-fresh-for=meme]");
    var xrpFresh = host.querySelector("[data-fresh-for=xrp]");
    fetchJson("memescan/data/latest_run.json").then(function (run) {
      badge(memeFresh, run.fetched_at);
    }).catch(function () { badge(memeFresh, null); });
    fetchJson("data/xrp_news.json").then(function (doc) {
      badge(xrpFresh, doc.generated_at);
      var item = (doc.items || [])[0];
      var line = host.querySelector("[data-xrp-headline]");
      if (item && line) {
        line.innerHTML = '<span class="chip chip-status">' + esc(item.status || "") + "</span> " + esc(item.headline) +
          ' <span class="meta">' + esc(C.shortDate(item.date)) + "</span>";
      }
    }).catch(function () { badge(xrpFresh, null); });
  }

  /* ---------- paper-bot data (big file, loaded off the critical path) ---------- */
  function afterNeo() {
    neoSettled = true;
    var section = $("leaderboard");
    if (section) section.classList.remove("is-loading");
    if (typeof window.renderHero === "function") window.renderHero();
    if (typeof window.renderLeaderboard === "function") window.renderLeaderboard();
    if (typeof window.renderPaperBotsHome === "function") window.renderPaperBotsHome();
    if (storiesSettled) renderBotTile();
    var board = window.NEW_EXPERIMENTS;
    badge("paper-bots-fresh", board && board.generated_at);
  }
  function loadNeo() {
    var section = $("leaderboard");
    if (section) section.classList.add("is-loading");
    addScript(assetUrl("new_experiments_data.js"), function () {
      window.__siftNeoPending = false;
      afterNeo();
    }, function () {
      window.__siftNeoPending = false;
      afterNeo();
    });
  }

  function init() {
    var lb = typeof SIFT !== "undefined" ? SIFT : null;
    badge("leaderboard-fresh", lb && (lb.lastUpdatedISO || lb.builtAt));
    if (lb && lb.nextUpdate && $("next-update")) $("next-update").textContent = lb.nextUpdate;

    Promise.all([
      fetchJson("data/trade_stories.json").catch(function () { return null; }),
      fetchJson("data/follow_money_bots.json").catch(function () { return null; })
    ]).then(function (pair) {
      storiesDoc = pair[0];
      botsDoc = pair[1];
      stories = C.topStories(storiesDoc, 0);
      window.__siftFreshStories = stories.length ? C.seenState(stories) : {};
      storiesSettled = true;
      badge("winners-fresh", storiesDoc && storiesDoc.as_of);
      badge("winners-fresh-2", storiesDoc && storiesDoc.as_of);
      badge("copy-bots-fresh", botsDoc && botsDoc.as_of);
      if (storiesDoc && storiesDoc.window_days && $("winners-window")) $("winners-window").textContent = storiesDoc.window_days + " days";
      renderStoryTiles();
      renderStoryCards();
      renderCopyBots();
      if (neoSettled) renderBotTile();
      if (window.siftChrome) window.siftChrome.refresh();
      loadNeo();
    });

    var root = document.querySelector("main");
    if (root) C.follows.bind(root);
    onVisible($("streams"), renderStreams, "300px 0px");
    var mk = $("markets");
    onVisible(mk, function () { addScript(assetUrl("markets.js")); }, "500px 0px");
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
