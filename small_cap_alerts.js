/* Small-Cap Stock Alerts: homepage preview and archive page.
   Reads data/small_cap_alerts/{feed,last_check,policy}.json with paths relative to the page, so it works under the /sift/ base path.
   Every field is written with textContent and links are limited to https URLs; nothing from the feed is parsed as HTML.
   A missing figure always renders as "Unavailable". */
(function () {
  "use strict";

  var BASE = "data/small_cap_alerts/";
  var PAGE_SIZE = 12;
  var state = { feed: null, check: null, policy: null, failed: false };

  function $(id) { return document.getElementById(id); }
  function fetchJson(name, optional) {
    return fetch(BASE + name, { cache: "no-cache" }).then(function (res) {
      if (res.status === 404 && optional) return null;
      if (!res.ok) throw new Error(name + " " + res.status);
      return res.json();
    });
  }
  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }
  function safeUrl(url) {
    try {
      var u = new URL(url);
      return u.protocol === "https:" ? u.href : null;
    } catch (err) { return null; }
  }
  function link(url, text, cls) {
    var href = safeUrl(url);
    if (!href) return el("span", cls, text);
    var a = el("a", cls, text);
    a.href = href;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    return a;
  }
  function stamp(value) {
    if (!value) return "Unavailable";
    var day = /^(\d{4})-(\d{2})-(\d{2})T00:00:00Z$/.exec(value);
    if (day) {
      var names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
      return names[+day[2] - 1] + " " + (+day[3]) + ", " + day[1];
    }
    if (typeof window.prettyEtStamp === "function") return window.prettyEtStamp(value);
    return String(value);
  }
  function num(value) { return typeof value === "number" && isFinite(value); }

  function money(v, digits) {
    if (!num(v)) return "Unavailable";
    return "$" + v.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }
  function compactMoney(v) {
    if (!num(v)) return "Unavailable";
    var abs = Math.abs(v);
    if (abs >= 1e9) return "$" + (v / 1e9).toFixed(2) + "B";
    if (abs >= 1e6) return "$" + (v / 1e6).toFixed(1) + "M";
    if (abs >= 1e3) return "$" + (v / 1e3).toFixed(0) + "K";
    return "$" + v.toFixed(0);
  }
  function compactCount(v) {
    if (!num(v)) return "Unavailable";
    if (v >= 1e6) return (v / 1e6).toFixed(2) + "M sh";
    if (v >= 1e3) return (v / 1e3).toFixed(0) + "K sh";
    return String(v) + " sh";
  }
  function pct(v) {
    if (!num(v)) return "Unavailable";
    return (v > 0 ? "+" : "") + v.toFixed(1) + "%";
  }
  function months(v) {
    if (!num(v)) return "Unavailable";
    return v.toFixed(v % 1 ? 1 : 0) + " months";
  }

  function lookup(list, id, fallback) {
    for (var i = 0; list && i < list.length; i++) if (list[i].id === id) return list[i];
    return { id: id, label: fallback || id };
  }
  function policyLabel(group, id) {
    var p = state.policy;
    return p ? lookup(p[group], id).label : id;
  }

  function flagsFor(a) {
    var out = [];
    var p = state.policy;
    if (!p) return out;
    var t = p.thresholds;
    var dv = a.volume_liquidity && a.volume_liquidity.avg_daily_dollar_volume_usd;
    if (num(dv) && dv < t.min_avg_daily_dollar_volume_usd) out.push("Thin trading: average daily dollar volume is below " + compactMoney(t.min_avg_daily_dollar_volume_usd));
    var rw = a.financing && a.financing.runway_months;
    if (num(rw) && rw < t.runway_warning_months) out.push("Short cash runway: under " + t.runway_warning_months + " months at the latest burn");
    return out;
  }

  function sourceLine(block) {
    var p = el("p", "sc-source");
    if (!block || (!block.source && !block.as_of)) {
      p.textContent = "As of: unavailable · Source: unavailable";
      return p;
    }
    p.appendChild(document.createTextNode("As of " + stamp(block.as_of) + " · Source: "));
    if (block.source) p.appendChild(link(block.source.url, block.source.label));
    else p.appendChild(document.createTextNode("unavailable"));
    return p;
  }

  function stat(label, value, tone, block, note) {
    var box = el("div", "stat sc-stat" + (tone ? " stat-" + tone : "") + (value === "Unavailable" ? " is-missing" : ""));
    box.appendChild(el("dt", null, label));
    var dd = el("dd", null, value);
    box.appendChild(dd);
    if (note) box.appendChild(el("p", "sc-stat-note", note));
    box.appendChild(sourceLine(block));
    return box;
  }

  function prominent(title, body, cls) {
    var box = el("section", "sc-block " + cls);
    box.appendChild(el("h4", null, title));
    box.appendChild(el("p", null, body));
    return box;
  }
  function listBlock(title, items) {
    var box = el("section", "sc-block sc-list");
    box.appendChild(el("h4", null, title));
    var ul = el("ul");
    (items || []).forEach(function (t) { ul.appendChild(el("li", null, t)); });
    box.appendChild(ul);
    return box;
  }

  function permalink(id) {
    var u = new URL("small-cap-alerts.html", location.href);
    u.search = "?alert=" + encodeURIComponent(id);
    return u.href;
  }

  function card(a, opts) {
    opts = opts || {};
    var art = el("article", "trade-story sc-card timing-" + a.timing + " type-" + a.alert_type);
    art.id = (opts.idPrefix || "alert-") + a.id;
    var kick = el("div", "story-kicker");
    kick.appendChild(el("span", "chip chip-section sc-type", policyLabel("alert_types", a.alert_type)));
    kick.appendChild(el("span", "chip sc-timing sc-timing-" + a.timing, state.policy ? state.policy.timing_labels[a.timing] : a.timing));
    var ev = state.policy ? lookup(state.policy.evidence_types, a.evidence_type) : { commitment: "" };
    var commit = state.policy && state.policy.commitment_labels ? state.policy.commitment_labels[ev.commitment] : "";
    if (commit) kick.appendChild(el("span", "chip chip-status sc-commit sc-commit-" + ev.commitment, commit));
    art.appendChild(kick);

    var head = el("div", "sc-head");
    head.appendChild(el("span", "sc-ticker", a.ticker));
    var who = el("div", "sc-who");
    who.appendChild(el("strong", null, a.company));
    who.appendChild(el("span", null, a.exchange + " · " + policyLabel("sectors", a.sector)));
    head.appendChild(who);
    art.appendChild(head);

    art.appendChild(el("h3", "story-headline", a.headline));
    art.appendChild(el("p", "story-meta", policyLabel("evidence_types", a.evidence_type) + " · Evidence public " + stamp(a.evidence_public_at) + " · Alert published " + stamp(a.published_at)));

    art.appendChild(prominent("Why now?", a.why_now, "sc-why"));
    var moved = prominent("Has it already moved?", a.already_moved, "sc-moved");
    var pm = a.price_move || {};
    var tone = num(pm.pct) ? (pm.pct > 0 ? "up" : pm.pct < 0 ? "down" : "flat") : "";
    moved.insertBefore(el("p", "sc-moved-num sc-tone-" + (tone || "none"),
      num(pm.pct) ? pct(pm.pct) + " since the evidence became public" : "Price move since the evidence became public: unavailable"), moved.children[1]);
    art.appendChild(moved);
    art.appendChild(prominent("What changed", a.what_changed, "sc-changed"));

    var flags = flagsFor(a);
    if (flags.length) {
      var fl = el("ul", "sc-flags");
      flags.forEach(function (t) { fl.appendChild(el("li", null, t)); });
      art.appendChild(fl);
    }

    var stats = el("dl", "story-stats sc-stats");
    stats.appendChild(stat("Market cap", compactMoney(a.market_cap.value_usd), "", a.market_cap));
    stats.appendChild(stat("Price at alert", money(a.price_at_alert.value_usd, 2), "", a.price_at_alert));
    stats.appendChild(stat("Move since evidence", pct(pm.pct), tone, pm,
      num(pm.from_price_usd) && num(pm.to_price_usd) ? money(pm.from_price_usd, 2) + " to " + money(pm.to_price_usd, 2) : null));
    var vl = a.volume_liquidity || {};
    stats.appendChild(stat("Avg daily $ volume", compactMoney(vl.avg_daily_dollar_volume_usd), "", vl,
      num(vl.latest_volume_shares) ? "Latest session: " + compactCount(vl.latest_volume_shares) + (num(vl.window_days) ? " · avg over " + vl.window_days + " days" : "") : "Latest session volume unavailable"));
    var fin = a.financing || {};
    stats.appendChild(stat("Cash runway", months(fin.runway_months), "", fin,
      "Cash " + compactMoney(fin.cash_usd) + (num(fin.quarterly_burn_usd) ? " · burn " + compactMoney(fin.quarterly_burn_usd) + "/qtr" : " · burn unavailable")));
    var dn = el("div", "stat sc-stat sc-dilution" + (fin.dilution_note ? "" : " is-missing"));
    dn.appendChild(el("dt", null, "Dilution and financing"));
    dn.appendChild(el("dd", fin.dilution_note ? "sc-text" : null, fin.dilution_note || "Unavailable"));
    stats.appendChild(dn);
    art.appendChild(stats);

    var more = el("details", "sc-more");
    if (!opts.compact) more.open = true;
    more.appendChild(el("summary", null, "Risks, what would invalidate it, and sources"));
    var inner = el("div", "sc-more-body");
    inner.appendChild(listBlock("Biggest risks", a.risks));
    inner.appendChild(listBlock("What would invalidate the thesis", a.invalidation));
    var evBox = el("section", "sc-block sc-evidence");
    evBox.appendChild(el("h4", null, "Underlying evidence"));
    var ul = el("ul");
    a.evidence.forEach(function (e) {
      var li = el("li");
      li.appendChild(link(e.url, e.label));
      var kind = state.policy ? lookup(state.policy.evidence.kinds, e.kind).label : e.kind;
      li.appendChild(el("span", "sc-ev-meta", " · " + kind + " · " + stamp(e.published_at)));
      ul.appendChild(li);
    });
    evBox.appendChild(ul);
    inner.appendChild(evBox);
    more.appendChild(inner);
    art.appendChild(more);

    var foot = el("p", "sc-foot");
    var perma = el("a", "text-btn", "Permanent link");
    perma.href = permalink(a.id);
    foot.appendChild(perma);
    foot.appendChild(el("span", "sc-id", " · " + a.id));
    art.appendChild(foot);
    art.appendChild(el("p", "story-disclaimer meta", "Educational research from public sources, not financial advice. Figures are as of the times shown."));
    return art;
  }

  function renderStatus(host) {
    if (!host) return;
    host.textContent = "";
    var feed = state.feed;
    var pub = el("p", "sc-status-line");
    pub.appendChild(el("b", null, "Last alert published: "));
    pub.appendChild(document.createTextNode(feed && feed.last_alert_published_at ? stamp(feed.last_alert_published_at) : (feed ? "none yet" : "unavailable")));
    var chk = el("p", "sc-status-line");
    chk.appendChild(el("b", null, "Last checked: "));
    if (state.check && state.check.checked_at) {
      chk.appendChild(document.createTextNode(stamp(state.check.checked_at) + " (scanner " + state.check.scanner_id + ")"));
    } else {
      chk.appendChild(document.createTextNode("no scanner run has reported yet"));
    }
    host.appendChild(pub);
    host.appendChild(chk);
  }

  function emptyMessage(feed, filtered) {
    var p = el("p", "sc-empty meta");
    p.setAttribute("role", "status");
    if (!feed) p.textContent = "Small-cap alerts could not be loaded. Try again shortly.";
    else if (filtered) p.textContent = "No alerts match these filters.";
    else p.textContent = "No alerts have been published yet. This section stays empty until the scanner finds a real alert backed by a public filing or release.";
    return p;
  }

  function loadAll() {
    return Promise.all([
      fetchJson("policy.json", true).catch(function () { return null; }),
      fetchJson("feed.json").catch(function () { return null; }),
      fetchJson("last_check.json", true).catch(function () { return null; })
    ]).then(function (r) {
      state.policy = r[0];
      state.feed = r[1];
      state.check = r[2];
      return state;
    });
  }

  function initHome() {
    var mount = $("small-cap-mount");
    if (!mount) return;
    loadAll().then(function () {
      renderStatus($("small-cap-status"));
      mount.textContent = "";
      var alerts = state.feed ? state.feed.alerts.slice(0, 3) : [];
      if (!alerts.length) { mount.appendChild(emptyMessage(state.feed, false)); return; }
      alerts.forEach(function (a) { mount.appendChild(card(a, { compact: true })); });
    });
  }

  function initArchive() {
    var list = $("sc-list");
    if (!list) return;
    var q = $("sc-q"), sector = $("sc-sector"), type = $("sc-type"), count = $("sc-count"), moreBtn = $("sc-more"), focus = $("sc-focus");
    var shown = PAGE_SIZE;
    var params = new URLSearchParams(location.search);

    function matches(a) {
      var term = q.value.trim().toLowerCase();
      if (term && a.ticker.toLowerCase().indexOf(term) === -1 && a.company.toLowerCase().indexOf(term) === -1) return false;
      if (sector.value && a.sector !== sector.value) return false;
      if (type.value && a.alert_type !== type.value) return false;
      return true;
    }
    function syncUrl() {
      var u = new URLSearchParams();
      if (q.value.trim()) u.set("q", q.value.trim());
      if (sector.value) u.set("sector", sector.value);
      if (type.value) u.set("type", type.value);
      if (params.get("alert")) u.set("alert", params.get("alert"));
      var s = u.toString();
      history.replaceState(null, "", location.pathname + (s ? "?" + s : "") + location.hash);
    }
    function render() {
      var all = state.feed ? state.feed.alerts : [];
      var hits = all.filter(matches);
      list.textContent = "";
      if (!hits.length) list.appendChild(emptyMessage(state.feed, !!all.length));
      hits.slice(0, shown).forEach(function (a) { list.appendChild(card(a, { compact: false })); });
      count.textContent = state.feed ? (hits.length === all.length ? all.length + " alert" + (all.length === 1 ? "" : "s") : hits.length + " of " + all.length + " alerts") : "";
      moreBtn.hidden = hits.length <= shown;
      syncUrl();
    }
    function renderFocus() {
      focus.textContent = "";
      focus.hidden = true;
      var id = params.get("alert");
      if (!id || !state.feed) return;
      var hit = state.feed.alerts.filter(function (a) { return a.id === id; })[0];
      focus.hidden = false;
      if (!hit) {
        focus.appendChild(el("p", "meta", "That alert is not in the feed. It may not have been published yet."));
        return;
      }
      focus.appendChild(el("h2", null, "Linked alert"));
      focus.appendChild(card(hit, { compact: false, idPrefix: "linked-" }));
      var clear = el("a", "text-btn", "Show the full archive");
      clear.href = "small-cap-alerts.html";
      focus.appendChild(clear);
    }

    loadAll().then(function () {
      renderStatus($("small-cap-status"));
      var sectors = state.policy ? state.policy.sectors : [];
      var types = state.policy ? state.policy.alert_types : [];
      sectors.forEach(function (s) { var o = el("option", null, s.label); o.value = s.id; sector.appendChild(o); });
      types.forEach(function (t) { var o = el("option", null, t.label); o.value = t.id; type.appendChild(o); });
      q.value = params.get("q") || "";
      sector.value = params.get("sector") || "";
      type.value = params.get("type") || "";
      [q, sector, type].forEach(function (c) {
        c.addEventListener("input", function () { shown = PAGE_SIZE; render(); });
      });
      moreBtn.addEventListener("click", function () { shown += PAGE_SIZE; render(); });
      $("sc-reset").addEventListener("click", function () { q.value = ""; sector.value = ""; type.value = ""; shown = PAGE_SIZE; render(); });
      renderFocus();
      render();
      if (params.get("alert")) {
        if (!focus.hidden && focus.scrollIntoView) focus.scrollIntoView({ block: "start" });
      }
    });
  }

  window.SiftSmallCap = { card: card, state: state };
  function boot() { initHome(); initArchive(); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
