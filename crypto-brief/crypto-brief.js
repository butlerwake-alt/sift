/* Crypto Daily Brief: self-contained homepage component.
   Mount point: any element with [data-crypto-brief]. Optional attributes:
     data-config="crypto-brief/config.json"   copy, display limits, stale threshold
     data-src="data/crypto-brief/brief.json"  published snapshot (written by crypto-brief/refresh.py)
   Paths are relative to the page, so the section works under the /sift/ base path.
   Presentation only: every number comes from the published JSON. Copy comes from config.json "copy". */
(function () {
  "use strict";

  var DEFAULTS = {
    display: { topCount: 10, newsCount: 5, watchlistCount: 5, staleAfterHours: 30 },
    copy: {
      kicker: "Research brief \u00b7 refreshed once a day",
      title: "Crypto Daily Brief",
      intro: "",
      marketsTitle: "Top 10 crypto by market cap",
      marketsSource: "Market data: CoinGecko (USD).",
      newsTitle: "Latest crypto news",
      newsIntro: "Daily digest, not a live feed.",
      watchlistTitle: "Emerging watchlist",
      watchlistIntro: "",
      watchlistNote: "",
      disclaimer: "Educational research, not financial advice."
    }
  };
  var HOUR = 3600000;
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function safeUrl(u) {
    return /^https?:\/\//i.test(String(u || "")) ? String(u) : "";
  }
  function nowMs() { return window.__SIFT_NOW || Date.now(); }
  function isNum(v) { return typeof v === "number" && isFinite(v); }

  /* ---------- formatting ---------- */
  function etStamp(value, withYear) {
    var ms = Date.parse(value);
    if (!isFinite(ms)) return "\u2014";
    try {
      var o = { timeZone: "America/New_York", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", hour12: true };
      if (withYear) o.year = "numeric";
      return new Intl.DateTimeFormat("en-US", o).format(ms) + " ET";
    } catch (e) {
      return new Date(ms).toISOString().replace("T", " ").slice(0, 16) + " UTC";
    }
  }
  function dayStamp(key) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(key || ""));
    return m ? MONTHS[+m[2] - 1] + " " + (+m[3]) + ", " + m[1] : "";
  }
  function ageText(ms) {
    var h = ms / HOUR;
    if (h < 1) return "less than an hour ago";
    if (h < 48) { var n = Math.floor(h); return n + (n === 1 ? " hour" : " hours") + " ago"; }
    var d = Math.floor(h / 24);
    return d + " days ago";
  }
  function usdPrice(v) {
    if (!isNum(v)) return "\u2014";
    var a = Math.abs(v), d = a >= 1000 ? 0 : a >= 1 ? 2 : a >= 0.01 ? 4 : 6;
    return "$" + v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function usdShort(v) {
    if (!isNum(v)) return "\u2014";
    var u = [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "K"]];
    for (var i = 0; i < u.length; i++) {
      if (Math.abs(v) >= u[i][0]) return "$" + (v / u[i][0]).toFixed(2).replace(/\.?0+$/, "") + u[i][1];
    }
    return "$" + Math.round(v).toLocaleString("en-US");
  }
  function pct(v) {
    if (!isNum(v)) return '<span class="cb-na">\u2014</span>';
    var cls = v > 0.005 ? "cb-up" : v < -0.005 ? "cb-down" : "cb-flat";
    var sign = v > 0.005 ? "+" : v < -0.005 ? "\u2212" : "";
    return '<span class="' + cls + '">' + sign + Math.abs(v).toFixed(2) + "%</span>";
  }
  function pctPlain(v) {
    return isNum(v) ? (v > 0 ? "+" : v < 0 ? "\u2212" : "") + Math.abs(v).toFixed(1) + "%" : "\u2014";
  }
  function link(url, text, cls) {
    var u = safeUrl(url);
    if (!u) return esc(text);
    return '<a' + (cls ? ' class="' + cls + '"' : "") + ' href="' + esc(u) + '" target="_blank" rel="noopener noreferrer">' + esc(text) + "</a>";
  }

  /* ---------- section status ---------- */
  /* state: empty (never refreshed) | fresh | stale. failed: latest attempt did not succeed. */
  function sectionStatus(section, cfg) {
    var limit = ((cfg.display || {}).staleAfterHours || DEFAULTS.display.staleAfterHours) * HOUR;
    if (!section || !section.last_success || !section.data) {
      return { state: "empty", failed: !!(section && section.last_error), ageMs: null };
    }
    var ts = Date.parse(section.last_success);
    if (!isFinite(ts)) return { state: "empty", failed: false, ageMs: null };
    var age = Math.max(0, nowMs() - ts);
    var failed = !!section.last_error && Date.parse(section.last_attempt || 0) > ts;
    return { state: age > limit ? "stale" : "fresh", failed: failed, ageMs: age, at: section.last_success };
  }
  function badge(status) {
    if (status.state === "empty") {
      return '<span class="fresh fresh-unknown" data-cb-state="empty"><i class="fresh-dot" aria-hidden="true"></i>No successful refresh yet</span>';
    }
    if (status.state === "stale") {
      return '<span class="fresh fresh-stale" data-cb-state="stale" title="Last successful refresh ' + esc(etStamp(status.at, true)) + '"><i class="fresh-dot" aria-hidden="true"></i>Stale \u00b7 last refreshed ' +
        esc(etStamp(status.at)) + " (" + esc(ageText(status.ageMs)) + ")</span>";
    }
    return '<span class="fresh fresh-recent" data-cb-state="fresh" title="Last successful refresh ' + esc(etStamp(status.at, true)) + '"><i class="fresh-dot" aria-hidden="true"></i>Updated ' + esc(ageText(status.ageMs)) + "</span>";
  }
  function failureNote(status) {
    if (!status.failed) return "";
    return '<p class="cb-note cb-note-warn" role="status">The latest refresh did not complete, so this shows the last valid snapshot (' + esc(etStamp(status.at, true)) + ").</p>";
  }
  function emptyState(what, status) {
    var extra = status.failed ? " The most recent attempt failed and will be retried at the next daily run." : " The first daily refresh will publish it.";
    return '<p class="cb-empty" role="status">' + esc(what) + " has no data yet." + extra + "</p>";
  }
  function head(title, intro, status, id) {
    return '<div class="cb-block-head"><div><h3 id="' + id + '">' + esc(title) + "</h3>" + (intro ? '<p class="cb-block-intro">' + esc(intro) + "</p>" : "") +
      '</div><span class="cb-badge-slot">' + badge(status) + "</span></div>";
  }

  /* ---------- markets ---------- */
  function renderMarkets(section, cfg, copy) {
    var status = sectionStatus(section, cfg);
    var h = head(copy.marketsTitle, "", status, "cb-markets-title");
    if (status.state === "empty") return h + emptyState("Market data", status);
    var d = section.data;
    var rows = (d.coins || []).slice(0, (cfg.display || {}).topCount || 10).map(function (c) {
      var tag = c.is_stablecoin ? ' <span class="cb-tag cb-tag-stable" title="Pegged to a currency, so its price barely moves">Stablecoin</span>' : "";
      return '<tr data-coin="' + esc(c.id) + '"><td class="cb-rank" data-label="Rank">' + esc(c.rank) + "</td>" +
        '<th scope="row" class="cb-coin" data-label="Coin"><span class="cb-coin-name">' + link(c.url, c.name) + '</span> <span class="cb-sym">' + esc(c.symbol) + "</span>" + tag + "</th>" +
        '<td class="cb-num cb-price" data-label="Price">' + esc(usdPrice(c.price)) + "</td>" +
        '<td class="cb-num" data-label="24h">' + pct(c.change_24h) + "</td>" +
        '<td class="cb-num" data-label="7d">' + pct(c.change_7d) + "</td>" +
        '<td class="cb-num" data-label="Market cap">' + esc(usdShort(c.market_cap)) + "</td>" +
        '<td class="cb-num" data-label="24h volume">' + esc(usdShort(c.volume_24h)) + "</td></tr>";
    }).join("");
    var src = d.source || {};
    return h + failureNote(status) +
      '<div class="cb-table-wrap"><table class="cb-table"><caption class="cb-sr">Top ' + esc((d.coins || []).length) + ' cryptocurrencies by market capitalization, in US dollars</caption>' +
      '<thead><tr><th scope="col" class="cb-rank">#</th><th scope="col">Coin</th><th scope="col" class="cb-num">Price</th><th scope="col" class="cb-num">24h</th><th scope="col" class="cb-num">7d</th>' +
      '<th scope="col" class="cb-num">Market cap</th><th scope="col" class="cb-num">24h volume</th></tr></thead><tbody>' + rows + "</tbody></table></div>" +
      '<p class="cb-foot">Snapshot ' + esc(etStamp(d.snapshot_at, true)) + " \u00b7 Source: " + link(src.url, src.name || "CoinGecko") + " (" + esc(d.currency || "USD") + "). " +
      "Stablecoins are included where they rank and are labeled.</p>";
  }

  /* ---------- news ---------- */
  function renderNews(section, cfg, copy) {
    var status = sectionStatus(section, cfg);
    var h = head(copy.newsTitle, copy.newsIntro, status, "cb-news-title");
    if (status.state === "empty") return h + emptyState("The news digest", status);
    var d = section.data;
    var items = (d.items || []).slice(0, (cfg.display || {}).newsCount || 5);
    var down = (d.feeds || []).filter(function (f) { return !f.ok; });
    var body;
    if (!items.length) {
      body = '<p class="cb-empty" role="status">No qualifying stories were published in the 24 hours before the latest refresh.</p>';
    } else {
      body = '<ol class="cb-news">' + items.map(function (s) {
        var also = (s.also_covered_by || []).map(function (o) { return link(o.url, o.publisher); });
        return '<li class="cb-story" data-story="' + esc(s.id) + '">' +
          '<span class="cb-tag cb-tag-topic">' + esc(s.topic_label) + "</span>" +
          '<h4 class="cb-headline">' + link(s.url, s.headline) + "</h4>" +
          '<p class="cb-story-meta"><span class="cb-pub">' + esc(s.publisher) + '</span> \u00b7 <time datetime="' + esc(s.published_at) + '">' + esc(etStamp(s.published_at)) + "</time>" +
          (also.length ? ' \u00b7 <span class="cb-also">Also reported by ' + also.join(", ") + "</span>" : "") + "</p>" +
          (s.description ? '<p class="cb-desc">' + esc(s.description) + "</p>" : "") + "</li>";
      }).join("") + "</ol>";
    }
    var foot = '<p class="cb-foot">Digest as of ' + esc(etStamp(d.snapshot_at, true)) + ". Headlines link to the original publisher; distinct events only, sponsored posts left out." +
      (down.length ? " " + esc(down.length) + " of " + esc((d.feeds || []).length) + " sources were unavailable in the latest refresh (" + esc(down.map(function (f) { return f.name; }).join(", ")) + ")." : "") + "</p>";
    return h + failureNote(status) + body + foot;
  }

  /* ---------- watchlist ---------- */
  function fill(text, vars) {
    return String(text || "").replace(/\{(\w+)\}/g, function (m, k) { return vars[k] != null ? vars[k] : m; });
  }
  function stat(label, value) {
    return "<div><dt>" + esc(label) + "</dt><dd>" + value + "</dd></div>";
  }
  function watchCard(c) {
    var badges = [];
    if (c.new_to_watchlist) badges.push('<span class="cb-tag cb-tag-new">New to the SIFT watchlist</span>');
    if (c.recently_launched) badges.push('<span class="cb-tag cb-tag-launch" title="Based on the project\u2019s reported genesis date">Recently launched token' + (c.launched_on ? " \u00b7 " + esc(dayStamp(c.launched_on)) : "") + "</span>");
    if (c.trending_search) badges.push('<span class="cb-tag cb-tag-trend" title="Search interest only. It did not qualify this coin.">Trending in search (context only)</span>');
    var reasons = (c.reasons || []).map(function (r) {
      var src = r.source ? '<span class="cb-source">Source: ' + link(r.source.url, r.source.title) + " \u2014 " + esc(r.source.publisher) + ", " + esc(etStamp(r.source.published_at)) + "</span>" : "";
      return '<li data-reason="' + esc(r.type) + '"><span>' + esc(r.text) + "</span>" + src + "</li>";
    }).join("");
    var mult = isNum(c.volume_multiple) ? c.volume_multiple.toFixed(1) + "\u00d7" : "\u2014";
    return '<article class="cb-card" data-coin="' + esc(c.id) + '">' +
      '<header class="cb-card-head"><h4>' + link(c.url, c.name) + ' <span class="cb-sym">' + esc(c.symbol) + '</span></h4><span class="cb-chip">Rank #' + esc(c.rank) + "</span></header>" +
      (badges.length ? '<p class="cb-badges">' + badges.join(" ") + "</p>" : "") +
      '<p class="cb-why-label">Why it\u2019s on the watchlist</p><ul class="cb-why">' + reasons + "</ul>" +
      '<dl class="cb-stats">' + stat("Price", esc(usdPrice(c.price))) + stat("7-day change", pct(c.change_7d)) + stat("24h change", pct(c.change_24h)) +
      stat("24h volume", esc(usdShort(c.volume_24h))) + stat("Prior " + (c.baseline_days || 7) + "-day median volume", esc(usdShort(c.volume_median))) + stat("Volume vs median", esc(mult)) +
      stat("Market cap", esc(usdShort(c.market_cap))) + "</dl>" +
      '<p class="cb-card-foot">Research candidate, not a recommendation or a paper-trading result.</p></article>';
  }
  function renderWatchlist(section, cfg, copy) {
    var status = sectionStatus(section, cfg);
    var d = section && section.data;
    var crit = (d && d.criteria) || {};
    var vars = {
      rankMin: crit.rankMin || 11, rankMax: crit.rankMax || 250,
      minVolume: usdShort(crit.minVolume24hUsd || 5000000)
    };
    var h = head(copy.watchlistTitle, fill(copy.watchlistIntro, vars), status, "cb-watch-title");
    var label = '<p class="cb-research-label"><span class="cb-chip cb-chip-research">Research watchlist</span> Not part of SIFT\u2019s paper-trading strategy results.</p>';
    if (status.state === "empty") return h + label + emptyState("The watchlist", status);
    var body;
    if (d.status === "building_history") {
      var have = d.history_days || 0, need = d.required_days || 7;
      body = '<div class="cb-building" role="status"><strong>Building volume history</strong>' +
        "<p>Volume spikes are measured against the median of the prior " + esc(need) + " daily snapshots. " + esc(have) + " of " + esc(need) +
        ' stored so far. Candidates appear once the baseline exists.</p><div class="cb-meter" aria-hidden="true"><i style="width:' + Math.min(100, Math.round(have / need * 100)) + '%"></i></div></div>';
    } else if (!(d.items || []).length) {
      body = '<p class="cb-empty" role="status">No coins met the criteria in the latest screen. That is a normal outcome, and the list is not padded.</p>';
    } else {
      body = '<div class="cb-watch">' + d.items.slice(0, (cfg.display || {}).watchlistCount || 5).map(watchCard).join("") + "</div>";
    }
    var rule = "";
    if (d.status !== "building_history") {
      rule = " Qualifies with a 7-day gain of at least " + esc(crit.minGain7dPct) + "% or recent news covered by at least " + esc(crit.catalystMinOutlets || 2) + " outlets, and in both cases 24-hour volume above " +
        esc(crit.volumeMultiple) + "\u00d7 the prior " + esc(crit.baselineDays) + "-day median." + (d.catalyst_rule_active === false ? " News was unavailable in this refresh, so only the gain rule ran." : "");
    }
    return h + label + failureNote(status) + body +
      '<p class="cb-foot">Screen as of ' + esc(etStamp(d.snapshot_at, true)) + " \u00b7 Source: " + link((d.source || {}).url, (d.source || {}).name || "CoinGecko") + "." + rule +
      (copy.watchlistNote ? " " + esc(copy.watchlistNote) : "") + "</p>";
  }

  /* ---------- page ---------- */
  function render(root, cfg, brief) {
    var copy = {};
    Object.keys(DEFAULTS.copy).forEach(function (k) { copy[k] = (cfg.copy && cfg.copy[k] != null) ? cfg.copy[k] : DEFAULTS.copy[k]; });
    var sections = (brief && brief.sections) || {};
    root.innerHTML =
      '<div class="cb-top"><p class="desk-label">' + esc(copy.kicker) + '</p><h2 id="cb-title">' + esc(copy.title) + "</h2>" +
      (copy.intro ? '<p class="cb-intro">' + esc(copy.intro) + "</p>" : "") + "</div>" +
      (brief ? "" : '<p class="cb-note cb-note-warn" role="status">The brief could not be loaded. Try again shortly.</p>') +
      '<div class="cb-block" id="cb-markets" aria-labelledby="cb-markets-title">' + renderMarkets(sections.markets, cfg, copy) + "</div>" +
      '<div class="cb-block" id="cb-news" aria-labelledby="cb-news-title">' + renderNews(sections.news, cfg, copy) + "</div>" +
      '<div class="cb-block cb-block-watch" id="cb-watchlist" aria-labelledby="cb-watch-title">' + renderWatchlist(sections.watchlist, cfg, copy) + "</div>" +
      '<p class="cb-disclaimer">' + esc(copy.disclaimer) + "</p>";
    root.setAttribute("data-cb-ready", "1");
  }

  function getJson(url) {
    return fetch(url, { cache: "no-cache" }).then(function (res) {
      if (!res.ok) throw new Error(url + " " + res.status);
      return res.json();
    });
  }

  function mount(root) {
    var cfgUrl = root.getAttribute("data-config") || "crypto-brief/config.json";
    var srcUrl = root.getAttribute("data-src") || "data/crypto-brief/brief.json";
    var cfgP = getJson(cfgUrl).catch(function () { return {}; });
    var briefP = getJson(srcUrl).catch(function () { return null; });
    return Promise.all([cfgP, briefP]).then(function (r) {
      render(root, r[0] || {}, r[1]);
    });
  }

  window.SiftCryptoBrief = { mount: mount, render: render, sectionStatus: sectionStatus, DEFAULTS: DEFAULTS };

  function boot() {
    var nodes = document.querySelectorAll("[data-crypto-brief]");
    for (var i = 0; i < nodes.length; i++) mount(nodes[i]);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
