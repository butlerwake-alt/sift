/* Homepage: Strategy Dashboard, Follow the Money preview, research feed teasers.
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
  var labList = null;
  var neoSettled = false;
  var storiesSettled = false;

  function renderStoryCards() {
    var host = $("winners-mount");
    if (!host) return;
    if (!stories.length) {
      host.innerHTML = '<p class="meta">' + (storiesDoc ? "No priced wins in the last " + esc(storiesDoc.window_days || 30) + " days yet." : "Trade stories could not be loaded. Try again shortly.") + "</p>";
      return;
    }
    var fresh = window.__siftFreshStories || {};
    var top = stories.slice(0, 6);
    host.innerHTML = top.map(function (s) { return C.storyCard(s, { isNew: !!fresh[s.id] }); }).join("");
    C.activateLazy(host);
  }

  function renderCopyBots() {
    var host = $("copy-bots-mount");
    if (!host) return;
    var bots = (botsDoc && botsDoc.bots) || [];
    if (!bots.length) {
      host.innerHTML = botsDoc ? "" : '<p class="meta">Copy bots could not be loaded. Try again shortly.</p>';
      return;
    }
    host.innerHTML = '<p class="desk-label">Paper copy bots</p><div class="fm-bot-grid-inner">' +
      bots.slice(0, 2).map(function (b) { return C.fmBotCard(b); }).join("") + "</div>";
    C.activateLazy(host);
  }

  function renderStreams() {
    var host = $("streams-mount");
    if (!host) return;
    var memeFresh = host.querySelector("[data-fresh-for=meme]");
    var xrpFresh = document.querySelector("[data-fresh-for=xrp]");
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

  function buildLab() {
    labList = null;
    if (!window.SiftLab) return;
    try {
      labList = window.SiftLab.build({ sift: typeof SIFT !== "undefined" ? SIFT : null, neo: window.NEW_EXPERIMENTS, copy: botsDoc });
    } catch (err) {
      labList = null;
    }
  }

  function paintDashStamp() {
    var stamp = $("paper-bots-stamp");
    var board = window.NEW_EXPERIMENTS;
    var latest = labList && window.SiftLab ? window.SiftLab.latestMarkDay(labList) : null;
    var pretty = typeof window.prettyEtStamp === "function" ? window.prettyEtStamp : function (v) { return v; };
    if ($("dash-mark-when")) {
      $("dash-mark-when").textContent = latest
        ? (window.SiftLabUI ? window.SiftLabUI.longDay(latest) : latest)
        : (board && board.generated_at ? pretty(board.generated_at) : "unavailable");
    }
    badge("dash-fresh", latest || (board && board.generated_at) || (typeof SIFT !== "undefined" && (SIFT.lastUpdatedISO || SIFT.builtAt)));
    if (stamp) {
      stamp.textContent = board
        ? "Forward paper only · " + (board.experiment_label || "New experiment") + " · board built " + pretty(board.generated_at)
        : "The newest paper bot file could not be loaded; showing the desk strategies and copy bots only.";
    }
  }

  function afterNeo() {
    neoSettled = true;
    var section = $("paper-bots");
    if (section) section.classList.remove("is-loading");
    if (typeof window.renderHero === "function") window.renderHero();
    buildLab();
    if (typeof window.renderPaperBotsHome === "function") window.renderPaperBotsHome(labList);
    paintDashStamp();
    if (labList && window.SiftLabUI) {
      window.SiftLabUI.mountHome($("paper-bots"), labList);
    } else {
      var feed = $("lab-feed");
      if (feed) feed.innerHTML = '<p class="meta">Paper strategy data could not be loaded. Try again shortly.</p>';
      var chart = $("dash-chart-host");
      if (chart) chart.innerHTML = '<p class="meta">Paper strategy data could not be loaded. Try again shortly.</p>';
      var preview = $("dash-strat-preview");
      if (preview) preview.innerHTML = '<p class="meta">Paper strategy data could not be loaded. Try again shortly.</p>';
    }
    badge("paper-bots-fresh", window.NEW_EXPERIMENTS && window.NEW_EXPERIMENTS.generated_at);
  }

  function loadNeo() {
    var section = $("paper-bots");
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
      renderStoryCards();
      renderCopyBots();
      if (window.siftChrome) window.siftChrome.refresh();
      /* Re-apply deep links after async story content changes page height. */
      if (/^#(winners|copy-bots)$/.test(location.hash || "")) {
        var target = document.getElementById((location.hash || "").slice(1));
        if (target && target.scrollIntoView) {
          setTimeout(function () { target.scrollIntoView({ block: "start" }); }, 40);
        }
      }
      loadNeo();
    });

    var root = document.querySelector("main");
    /* Follow / Following controls removed; View disclosures links go to trader history. */
    onVisible($("streams") || $("research-feed"), renderStreams, "300px 0px");
    var mk = $("markets");
    onVisible(mk, function () { addScript(assetUrl("markets.js")); }, "500px 0px");
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
