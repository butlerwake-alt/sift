/* Renders follow_money.html from data/follow_money.json + trade_stories.json. Research only. */
(function () {
  "use strict";

  var DATA_URL = "data/follow_money.json";
  var STORIES_URL = "data/trade_stories.json";
  var FM_LIMIT = 12;
  var STORE_KEY = "sift.followMoney.v1";
  var NFA = "Research only, not financial advice. Place any trade yourself at your own broker.";

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null && text !== "") node.textContent = text;
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function loadFollow() {
    try {
      var parsed = JSON.parse(localStorage.getItem(STORE_KEY) || "[]");
      return Array.isArray(parsed) ? parsed : [];
    } catch (err) {
      return [];
    }
  }

  function saveFollow(rows) {
    localStorage.setItem(STORE_KEY, JSON.stringify(rows));
  }

  function followId(sectionId, entity) {
    return sectionId + ":" + String(entity || "").toLowerCase().replace(/\s+/g, "-");
  }

  function isFollowed(rows, id) {
    return rows.some(function (row) { return row.id === id; });
  }

  function qsVersion(url) {
    var src = (document.querySelector('script[src*="follow_money.js"]') || {}).src || "";
    var q = src.indexOf("?") >= 0 ? src.slice(src.indexOf("?")) : "";
    return url + q;
  }

  function pct(v, digits) {
    if (v == null || !isFinite(v)) return "—";
    var d = digits == null ? 1 : digits;
    var sign = v > 0.0005 ? "+" : v < -0.0005 ? "−" : "";
    return sign + (Math.abs(v) * 100).toFixed(d) + "%";
  }

  function winRatePct(v) {
    if (v == null || !isFinite(v)) return "—";
    return (Math.abs(v) * 100).toFixed(0) + "%";
  }

  function personSlug(sectionId, card) {
    var who = card.who || card.entity || "";
    var key = (sectionId === "congress" || sectionId === "insiders") ? who : (card.entity || who);
    return sectionId + "-" + String(key || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  }

  function tone(v) {
    if (v == null || !isFinite(v)) return "flat";
    if (v > 0.0005) return "up";
    if (v < -0.0005) return "down";
    return "flat";
  }

  function money(v) {
    if (v == null || !isFinite(v)) return "—";
    return "$" + Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function copyWithStatus(btn, text, statusNode) {
    var chrome = window.siftChrome;
    var label = btn.textContent;
    var done = function () {
      btn.textContent = "Copied ✓";
      btn.classList.add("is-copied");
      if (statusNode) statusNode.textContent = "Copied ✓ Research only.";
      setTimeout(function () { btn.textContent = label; btn.classList.remove("is-copied"); }, 1800);
    };
    var fail = function () {
      if (statusNode) statusNode.textContent = "Could not copy. Select the text on the card instead.";
      else btn.textContent = "Copy failed";
    };
    if (chrome && chrome.copyText) chrome.copyText(text).then(done, fail);
    else fail();
  }

  function copyButton(text, label, statusNode) {
    var btn = el("button", "text-btn copy-btn", label || "Copy");
    btn.type = "button";
    btn.addEventListener("click", function (event) {
      event.stopPropagation();
      copyWithStatus(btn, text, statusNode);
    });
    return btn;
  }

  function linesFor(cards) {
    return cards.filter(function (c) { return c.copy_line; }).map(function (c) { return c.copy_line; });
  }

  function csvFor(section) {
    var rows = (section.cards || []).filter(function (c) { return c.csv && Object.keys(c.csv).length; });
    if (!rows.length) return "";
    var cols = Object.keys(rows[0].csv);
    var esc = function (v) {
      var t = v == null ? "" : String(v);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    };
    var out = [cols.join(",")];
    rows.forEach(function (c) { out.push(cols.map(function (k) { return esc(c.csv[k]); }).join(",")); });
    out.push("");
    out.push(esc(NFA));
    return out.join("\n");
  }

  function avatar(initials) {
    var span = el("span", "fm-avatar", initials || "?");
    span.setAttribute("aria-hidden", "true");
    return span;
  }

  function storyChart(chart) {
    var wrap = el("div", "story-chart tone-" + (chart.direction === "up" ? "up" : chart.direction === "down" ? "down" : "flat"));
    var pts = (chart && chart.points) || [];
    if (pts.length < 2) {
      wrap.append(el("p", "meta", "Chart unavailable"));
      return wrap;
    }
    var w = 320, h = 120, padL = 4, padR = 58, padT = 10, padB = 18;
    var values = pts.map(function (p) { return p.c; });
    var min = Math.min.apply(null, values), max = Math.max.apply(null, values);
    var span = max - min || 1;
    var xy = pts.map(function (p, i) {
      var x = padL + (i / (pts.length - 1)) * (w - padL - padR);
      var y = padT + (1 - (p.c - min) / span) * (h - padT - padB);
      return { x: x, y: y, d: p.d, c: p.c };
    });
    var line = xy.map(function (p) { return p.x.toFixed(1) + "," + p.y.toFixed(1); }).join(" ");
    var area = padL + "," + (h - padB) + " " + line + " " + xy[xy.length - 1].x.toFixed(1) + "," + (h - padB);
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 " + w + " " + h);
    svg.setAttribute("class", "story-chart-svg");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "Price path for " + (chart.latest_price != null ? money(chart.latest_price) : "ticker"));

    var defs = document.createElementNS(svg.namespaceURI, "defs");
    var grad = document.createElementNS(svg.namespaceURI, "linearGradient");
    grad.setAttribute("id", "storyFill");
    grad.setAttribute("x1", "0"); grad.setAttribute("y1", "0");
    grad.setAttribute("x2", "0"); grad.setAttribute("y2", "1");
    var s1 = document.createElementNS(svg.namespaceURI, "stop");
    s1.setAttribute("offset", "0%"); s1.setAttribute("stop-color", "currentColor"); s1.setAttribute("stop-opacity", "0.28");
    var s2 = document.createElementNS(svg.namespaceURI, "stop");
    s2.setAttribute("offset", "100%"); s2.setAttribute("stop-color", "currentColor"); s2.setAttribute("stop-opacity", "0.02");
    grad.appendChild(s1); grad.appendChild(s2); defs.appendChild(grad); svg.appendChild(defs);

    var polyArea = document.createElementNS(svg.namespaceURI, "polygon");
    polyArea.setAttribute("points", area);
    polyArea.setAttribute("fill", "url(#storyFill)");
    svg.appendChild(polyArea);

    var poly = document.createElementNS(svg.namespaceURI, "polyline");
    poly.setAttribute("points", line);
    poly.setAttribute("fill", "none");
    poly.setAttribute("stroke", "currentColor");
    poly.setAttribute("stroke-width", "2");
    poly.setAttribute("stroke-linejoin", "round");
    poly.setAttribute("stroke-linecap", "round");
    svg.appendChild(poly);

    // Trade marker + arrow
    var tradeIdx = 0;
    for (var i = 0; i < pts.length; i++) {
      if (pts[i].d >= chart.trade_date) { tradeIdx = i; break; }
      tradeIdx = i;
    }
    var tm = xy[tradeIdx];
    var marker = document.createElementNS(svg.namespaceURI, "circle");
    marker.setAttribute("cx", tm.x); marker.setAttribute("cy", tm.y);
    marker.setAttribute("r", "4.5");
    marker.setAttribute("fill", "currentColor");
    marker.setAttribute("stroke", "var(--bg, #0a1018)");
    marker.setAttribute("stroke-width", "2");
    svg.appendChild(marker);

    var arrowY = Math.max(14, tm.y - 16);
    var arrow = document.createElementNS(svg.namespaceURI, "path");
    arrow.setAttribute("d", "M" + tm.x + " " + (arrowY - 8) + " L" + tm.x + " " + (tm.y - 7));
    arrow.setAttribute("stroke", "currentColor");
    arrow.setAttribute("stroke-width", "1.5");
    arrow.setAttribute("marker-end", "none");
    svg.appendChild(arrow);
    var head = document.createElementNS(svg.namespaceURI, "polygon");
    head.setAttribute("points", tm.x + "," + (tm.y - 6) + " " + (tm.x - 4) + "," + (tm.y - 12) + " " + (tm.x + 4) + "," + (tm.y - 12));
    head.setAttribute("fill", "currentColor");
    svg.appendChild(head);

    var last = xy[xy.length - 1];
    var label = document.createElementNS(svg.namespaceURI, "text");
    label.setAttribute("x", Math.min(last.x + 6, w - 4));
    label.setAttribute("y", last.y + 4);
    label.setAttribute("text-anchor", "start");
    label.setAttribute("class", "story-px-label");
    var pxText = money(chart.latest_price);
    if (pxText.length > 7) pxText = "$" + Number(chart.latest_price).toFixed(0);
    label.textContent = pxText;
    svg.appendChild(label);

    wrap.appendChild(svg);
    return wrap;
  }

  function storyCard(story) {
    var article = el("article", "trade-story tone-" + tone(story.return_from_trade));
    article.id = story.id;
    var head = el("div", "story-head");
    head.append(avatar(story.initials));
    var titles = el("div", "story-titles");
    titles.append(el("h3", "story-headline", story.headline));
    titles.append(el("p", "story-meta", (story.who_short || story.who) + " · $" + story.ticker));
    head.append(titles);
    article.append(head);
    article.append(storyChart(story.chart || {}));
    article.append(el("p", "story-result tone-" + tone(story.return_from_trade), story.result_line));
    article.append(el("p", "story-copy", story.copy_line));
    if (story.disclosure_lag_days != null) {
      article.append(el("p", "story-lag", "Disclosure lag: " + story.disclosure_lag_days + " day" + (story.disclosure_lag_days === 1 ? "" : "s")));
    }
    var actions = el("div", "story-actions");
    var follow = el("a", "btn-cta story-follow", "View " + (story.who_short || "trader") + "’s trades");
    follow.href = "#trader=" + encodeURIComponent(story.trader_id);
    actions.append(follow);
    if (story.source_url) {
      var src = el("a", "text-btn", "Filing");
      src.href = story.source_url;
      src.target = "_blank";
      src.rel = "noopener noreferrer";
      actions.append(src);
    }
    article.append(actions);
    article.append(el("p", "story-disclaimer", "Past performance is not indicative of future results. Research, not advice."));
    return article;
  }

  function renderStories(mount, storiesDoc) {
    var section = el("section", "fm-stories");
    section.id = "trade-stories";
    section.append(el("h2", "", "Biggest moves (last 30 days)"));
    section.append(el("p", "lede-tight", "Real closes only. Wins for buys are stock gains; for sales, a drop after the sale is a loss avoided. No claims about why they traded."));
    var grid = el("div", "story-grid");
    var list = (storiesDoc && storiesDoc.stories) || [];
    if (!list.length) {
      grid.append(el("p", "meta", "No priced wins in the last 30 days yet."));
    } else if (window.SiftCards) {
      grid.innerHTML = window.SiftCards.topStories(storiesDoc, 0).map(function (s) { return window.SiftCards.storyCard(s); }).join("");
      window.SiftCards.activateLazy(grid);
    } else {
      list.forEach(function (s) { grid.append(storyCard(s)); });
    }
    section.append(grid);
    section.append(el("p", "disclaimer-line", (storiesDoc && storiesDoc.disclaimer) || NFA));
    mount.append(section);
  }

  function leaderboardCards(board) {
    var wrap = el("div", "lb-top-cards");
    (board.top || []).forEach(function (row) {
      var card = el("article", "fm-lb-card");
      var top = el("div", "fm-lb-top");
      top.append(el("span", "fm-lb-rank", "#" + row.rank));
      top.append(avatar(row.initials));
      card.append(top);
      var link = el("a", "fm-lb-name", row.entity);
      link.href = "#trader=" + encodeURIComponent(row.id);
      card.append(link);
      card.append(el("p", "bot-ret tone-" + tone(row.avg_return), pct(row.avg_return)));
      card.append(el("p", "meta", "Win rate " + winRatePct(row.win_rate) + " · " + row.n_scored + " scored trades"));
      wrap.append(card);
    });
    return wrap;
  }

  function leaderboardTable(board) {
    var wrap = el("div", "rtable fm-lb-table");
    wrap.tabIndex = 0;
    var table = el("table");
    table.id = "fm-leaderboard-table";
    var thead = el("thead");
    var hr = el("tr");
    ["Rank", "Trader", "Avg result", "Win rate", "Scored", "Missing prices", "Stream"].forEach(function (label, i) {
      var th = el("th", "", label);
      th.scope = "col";
      if (i >= 2 && i <= 4) {
        th.className = "is-sortable";
        th.dataset.sort = ["", "", "avg_return", "win_rate", "n_scored"][i];
        th.tabIndex = 0;
        th.setAttribute("role", "button");
      }
      hr.append(th);
    });
    thead.append(hr);
    table.append(thead);
    var tbody = el("tbody");
    var traders = (board.traders || []).filter(function (t) { return t.eligible; });
    function paint(rows) {
      clear(tbody);
      rows.forEach(function (row, idx) {
        var tr = el("tr");
        tr.append(el("td", "", String(idx + 1)));
        var nameTd = el("td");
        var a = el("a", "", row.entity);
        a.href = "#trader=" + encodeURIComponent(row.id);
        nameTd.append(a);
        tr.append(nameTd);
        tr.append(el("td", "tone-" + tone(row.avg_return), pct(row.avg_return)));
        tr.append(el("td", "", winRatePct(row.win_rate)));
        tr.append(el("td", "", String(row.n_scored)));
        tr.append(el("td", "", String(row.missing_price_count || 0)));
        tr.append(el("td", "", row.section));
        tbody.append(tr);
      });
    }
    paint(traders);
    table.append(tbody);
    wrap.append(table);

    var sortState = { key: "avg_return", dir: -1 };
    function sortBy(key) {
      if (sortState.key === key) sortState.dir *= -1;
      else { sortState.key = key; sortState.dir = -1; }
      var rows = traders.slice().sort(function (a, b) {
        var av = a[key], bv = b[key];
        if (av == null && bv == null) return 0;
        if (av == null) return 1;
        if (bv == null) return -1;
        return av === bv ? 0 : (av > bv ? sortState.dir : -sortState.dir);
      });
      paint(rows);
    }
    thead.addEventListener("click", function (ev) {
      var th = ev.target.closest("th[data-sort]");
      if (!th || !th.dataset.sort) return;
      sortBy(th.dataset.sort);
    });
    return wrap;
  }

  function renderLeaderboard(mount, doc) {
    var board = (doc.performance && doc.performance.leaderboard) || { top: [], traders: [], min_trades: 3 };
    var section = el("section", "fm-leaderboard fold");
    section.id = "fm-leaderboard";
    section.setAttribute("data-fold-group", "follow");
    section.append(foldHeading("Trader leaderboard", "Min " + (board.min_trades || 3) + " scored trades", "fm-leaderboard-panel"));
    var body = el("div", "fold-body");
    body.id = "fm-leaderboard-panel";
    var inner = el("div", "fold-inner");
    inner.append(el("p", "", board.metric || "Ranked by average disclosure-to-date result."));
    inner.append(el("p", "fm-nfa", "Research only. A high historical result is not proof it will continue."));
    if ((board.top || []).length) inner.append(leaderboardCards(board));
    else inner.append(el("p", "meta", "Not enough scored traders yet for a leaderboard."));
    inner.append(el("h3", "", "All eligible traders"));
    inner.append(leaderboardTable(board));
    body.append(inner);
    section.append(body);
    mount.append(section);
  }

  function perfBits(card) {
    var perf = card.performance;
    if (!perf) return null;
    var box = el("div", "trade-perf");
    if (perf.price_missing) {
      box.append(el("p", "perf-missing", perf.note || "Price history unavailable."));
      return box;
    }
    var ret = perf.return_from_trade;
    var copyRet = perf.return_from_disclosure;
    box.append(el("p", "perf-main tone-" + tone(ret),
      pct(ret) + " since trade" + (perf.days_since_trade != null ? " · " + perf.days_since_trade + "d" : "")));
    box.append(el("p", "perf-copy",
      "Share-price change since disclosure: " + pct(copyRet) +
      (perf.days_since_disclosure != null ? " · " + perf.days_since_disclosure + "d since filing" : "")));
    if (perf.disclosure_lag_days != null) {
      box.append(el("p", "perf-lag", "Disclosure lag: " + perf.disclosure_lag_days + " days"));
    }
    if (perf.note) box.append(el("p", "meta", perf.note));
    return box;
  }

  function cardNode(section, card) {
    var article = el("details", "signal-card fm-card");
    article.id = card.id;
    var toggle = el("summary", "fm-sum");
    var weight = (card.weights || []).length ? " · " + card.weights.join(", ") : "";
    if (card.sample) toggle.append(el("span", "chip chip-sample", "Sample"));
    else if (card.sector) toggle.append(el("span", "chip chip-sector", card.sector));
    var perf = card.performance;
    var retLabel = "";
    if (perf && !perf.price_missing && perf.return_from_trade != null) {
      retLabel = pct(perf.return_from_trade);
    } else if (perf && perf.price_missing) {
      retLabel = "No price";
    }
    toggle.append(el("span", "row-name",
      (section.id === "funds" || section.id === "insiders" || section.id === "crypto"
        ? card.what + " · " + card.action + weight
        : card.what + " · " + card.action)));
    var right = el("span", "row-pnl" + (retLabel && retLabel !== "No price" ? " tone-" + tone(perf.return_from_trade) : ""));
    right.textContent = retLabel || (card.public_date && card.public_date !== "—"
      ? (section.public_label || "Public") + " " + card.public_date : "");
    toggle.append(right);
    article.append(toggle);
    article.addEventListener("toggle", function () {
      if (!article.open || article.dataset.built === "1") return;
      article.dataset.built = "1";
      article.append(cardBody(section, card));
    });
    return article;
  }

  function cardBody(section, card) {
    var body = el("div", "drawer-body fm-card-body");
    var desk = el("div", "drawer-desk signal-desk");
    if (card.sample) desk.append(el("span", "chip chip-sample", "Sample"));
    else if (card.sector) desk.append(el("span", "chip chip-sector", card.sector));
    desk.append(el("strong", "", card.who));
    body.append(desk);

    var bits = perfBits(card);
    if (bits) body.append(bits);

    var dl = el("dl", "signal-facts");
    [
      ["Who", card.who],
      ["What", card.what + " · " + card.action],
      ["When public", (section.public_label || "Public") + ": " + card.public_date],
      [section.as_of_label || "As of", card.trade_date],
      ["Detail", card.detail],
      ["Why it matters", card.why],
      ["Confidence", card.confidence],
      ["Caveats", card.caveats]
    ].forEach(function (pair) {
      if (pair[1] == null || pair[1] === "") return;
      var wrap = el("div");
      wrap.append(el("dt", "", pair[0]));
      wrap.append(el("dd", "", pair[1]));
      dl.append(wrap);
    });
    if (card.source_url && !card.sample) {
      var wrap = el("div");
      wrap.append(el("dt", "", "Source"));
      var dd = el("dd");
      var a = el("a", "", "Open the original filing");
      a.href = card.source_url;
      a.rel = "noopener noreferrer";
      a.target = "_blank";
      dd.append(a);
      wrap.append(dd);
      dl.append(wrap);
    }
    body.append(dl);
    if (card.copy_line) {
      var row = el("div", "copy-actions");
      row.append(el("code", "copy-line", card.copy_line));
      row.append(copyButton(card.copy_line + "\n" + NFA, "Copy disclosure text"));
      body.append(row);
    }
    return body;
  }

  function followButton(section, entity, rows) {
    var id = followId(section.id, entity);
    var btn = el("button", "follow-btn" + (isFollowed(rows, id) ? " is-on" : ""));
    btn.type = "button";
    btn.setAttribute("data-follow-id", id);
    btn.setAttribute("data-follow-label", entity);
    btn.setAttribute("data-follow-section", section.id);
    btn.textContent = isFollowed(rows, id) ? "Following" : "Follow";
    btn.setAttribute("aria-pressed", isFollowed(rows, id) ? "true" : "false");
    return btn;
  }

  function listText(section, cards, title) {
    var lines = [title || ("SIFT Paper Trail: " + section.title), NFA, "Disclosure lag: " + section.lag, ""];
    linesFor(cards || section.cards || []).forEach(function (line) { lines.push(line); });
    lines.push("");
    lines.push("Source: " + section.source_url);
    return lines.join("\n");
  }

  function renderList(mount) {
    var rows = loadFollow();
    clear(mount);
    if (!rows.length) {
      mount.append(el("p", "fm-empty", "Nothing followed yet. Follow is saved in this browser only."));
      return;
    }
    var ul = el("ul", "follow-items");
    rows.forEach(function (row) {
      var li = el("li");
      li.append(el("span", "", row.label + " · " + row.section));
      var remove = el("button", "follow-btn is-on", "Remove");
      remove.type = "button";
      remove.setAttribute("data-follow-id", row.id);
      remove.setAttribute("data-follow-remove", "1");
      li.append(remove);
      ul.append(li);
    });
    mount.append(ul);
  }

  function foldHeading(title, summary, controls) {
    var heading = el("h2", "fold-heading");
    var btn = el("button", "fold-toggle");
    btn.type = "button";
    btn.setAttribute("aria-expanded", "false");
    btn.setAttribute("aria-controls", controls);
    btn.append(el("span", "fold-name", title));
    btn.append(el("span", "fold-sum", summary));
    var chev = el("span", "fold-chevron");
    chev.setAttribute("aria-hidden", "true");
    btn.append(chev);
    heading.append(btn);
    return heading;
  }

  function traderIdFromHash() {
    var h = (location.hash || "").replace(/^#/, "");
    if (h.indexOf("trader=") === 0) return decodeURIComponent(h.slice(7));
    return null;
  }

  function findTrader(doc, traderId) {
    var board = doc.performance && doc.performance.leaderboard;
    if (board) {
      for (var i = 0; i < (board.traders || []).length; i++) {
        if (board.traders[i].id === traderId) return board.traders[i];
      }
    }
    // Fallback: build a lightweight view from cards.
    for (var s = 0; s < (doc.sections || []).length; s++) {
      var section = doc.sections[s];
      for (var c = 0; c < (section.cards || []).length; c++) {
        var card = section.cards[c];
        var entity = card.entity || card.who;
        var slug = section.id + "-" + String(entity || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
        if (slug === traderId || slug.indexOf(traderId) === 0) {
          return { id: traderId, entity: entity, who: card.who, section: section.id, trades: null };
        }
      }
    }
    return null;
  }

  function renderTrader(mount, doc, traderId) {
    var trader = findTrader(doc, traderId);
    clear(mount);
    var back = el("p");
    var backLink = el("a", "back", "← Back to Paper Trail");
    backLink.href = "#trade-stories";
    backLink.addEventListener("click", function () {
      history.replaceState(null, "", location.pathname + location.search);
      paint(doc, currentStories);
    });
    back.append(backLink);
    mount.append(back);
    if (!trader) {
      mount.append(el("p", "fm-error", "Trader not found."));
      return;
    }
    var head = el("div", "trader-head");
    head.append(avatar(trader.initials || "?"));
    var titles = el("div");
    var rawName = trader.who || trader.entity || "Trader";
    var nice = String(rawName).split(/,|\(|·/)[0].trim();
    titles.append(el("h1", "", nice || rawName));
    if (nice && nice !== rawName) titles.append(el("p", "meta", rawName));
    titles.append(el("p", "meta", (trader.section || "") +
      (trader.avg_return != null ? " · Avg " + pct(trader.avg_return) + " · Win rate " + winRatePct(trader.win_rate) : "")));
    head.append(titles);
    mount.append(head);
    mount.append(el("p", "disclaimer-line", "Past performance is not indicative of future results. Research, not advice."));

    var trades = trader.trades;
    if (!trades || !trades.length) {
      trades = [];
      (doc.sections || []).forEach(function (section) {
        (section.cards || []).forEach(function (card) {
          if (personSlug(section.id, card) !== traderId &&
              (card.who !== trader.who && (card.entity || card.who) !== trader.entity)) {
            return;
          }
          var perf = card.performance || {};
          trades.push({
            card_id: card.id,
            ticker: (perf.ticker || card.what),
            action: card.action,
            trade_date: card.trade_date,
            public_date: card.public_date,
            return_from_trade: perf.return_from_trade,
            return_from_disclosure: perf.return_from_disclosure,
            days_since_trade: perf.days_since_trade,
            price_missing: perf.price_missing,
            source_url: card.source_url
          });
        });
      });
    }

    var list = el("div", "trader-trades");
    if (!trades.length) list.append(el("p", "meta", "No scored trades on file."));
    trades.forEach(function (t) {
      var row = el("article", "trader-trade");
      row.append(el("h3", "", "$" + t.ticker + " · " + t.action));
      row.append(el("p", "meta", "Traded " + t.trade_date + " · Filed " + t.public_date));
      if (t.price_missing) row.append(el("p", "perf-missing", "Price history unavailable."));
      else {
        row.append(el("p", "perf-main tone-" + tone(t.return_from_trade),
          pct(t.return_from_trade) + " since trade" + (t.days_since_trade != null ? " · " + t.days_since_trade + "d" : "")));
        row.append(el("p", "perf-copy", "Share-price change since disclosure: " + pct(t.return_from_disclosure)));
      }
      if (t.source_url) {
        var a = el("a", "", "Open filing");
        a.href = t.source_url; a.target = "_blank"; a.rel = "noopener noreferrer";
        row.append(a);
      }
      list.append(row);
    });
    mount.append(list);
  }

  var currentDoc = null;
  var currentStories = null;
  var freshFilter = "all";
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function shortDay(value) {
    var s = String(value || "");
    if (s.indexOf(" to ") >= 0) {
      return s.split(" to ").map(function (part) { return shortDay(part); }).join(" to ");
    }
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s);
    if (!m) return s || "—";
    return MONTHS[+m[2] - 1] + " " + (+m[3]) + ", " + m[1];
  }

  function datesConsistent(card) {
    var trade = parseDay(card.trade_date);
    var pub = parseDay(card.public_date);
    if (trade == null || pub == null) return false;
    if (trade > pub) return false;
    var tradeYear = new Date(trade).getUTCFullYear();
    var pubYear = new Date(pub).getUTCFullYear();
    return tradeYear >= pubYear - 1;
  }

  function parseDay(value) {
    var s = String(value || "").trim();
    if (!s || s === "—") return null;
    if (s.indexOf(" to ") >= 0) s = s.split(" to ").pop().trim();
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s);
    if (!m) return null;
    return Date.UTC(+m[1], +m[2] - 1, +m[3]);
  }

  function cardTicker(card) {
    var perf = card.performance || {};
    return String(perf.ticker || (card.tickers && card.tickers[0]) || card.what || "").toUpperCase();
  }

  function insiderKey(card) {
    return String(card.who || card.entity || "").trim().toLowerCase().replace(/\s+/g, " ");
  }

  function leaderboardIndex(doc) {
    var board = (doc.performance && doc.performance.leaderboard) || {};
    var map = {};
    (board.traders || []).forEach(function (row) {
      if (row && row.id) map[row.id] = row;
    });
    return map;
  }

  function slugOf(sectionId, card) {
    var who = card.who || card.entity || "";
    var key = (sectionId === "congress" || sectionId === "insiders") ? who : (card.entity || who);
    return (sectionId + "-" + String(key || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")).slice(0, 80);
  }

  function clusterCounts(doc) {
    var buys = [];
    (doc.sections || []).forEach(function (section) {
      if (section.id !== "insiders") return;
      (section.cards || []).forEach(function (card) {
        var perf = card.performance || {};
        var kind = perf.action_kind || "";
        if (kind !== "buy") return;
        var day = parseDay(card.trade_date);
        var ticker = cardTicker(card);
        var who = insiderKey(card);
        if (day == null || !ticker || !who) return;
        buys.push({ card: card, ticker: ticker, day: day, who: who });
      });
    });
    var counts = {};
    buys.forEach(function (row) {
      var peers = {};
      buys.forEach(function (other) {
        if (other.ticker !== row.ticker) return;
        if (Math.abs(other.day - row.day) / 86400000 <= 7) peers[other.who] = true;
      });
      counts[row.card.id] = Object.keys(peers).length;
    });
    return counts;
  }

  function freshBuyRows(doc) {
    var lb = leaderboardIndex(doc);
    var clusters = clusterCounts(doc);
    var rows = [];
    (doc.sections || []).forEach(function (section) {
      (section.cards || []).forEach(function (card) {
        var perf = card.performance || {};
        var kind = perf.action_kind || "";
        var days = perf.days_since_disclosure;
        var lag = perf.disclosure_lag_days;
        var consistent = datesConsistent(card);
        var isFresh = typeof card.is_fresh_buy === "boolean"
          ? card.is_fresh_buy
          : (kind === "buy" && consistent && days != null && days <= 5);
        if (!isFresh || !consistent) return;
        var stats = card.leaderboard_stats || lb[slugOf(section.id, card)] || null;
        var clusterCount = card.cluster_count != null ? card.cluster_count : (clusters[card.id] || 0);
        var isCluster = typeof card.is_cluster_buy === "boolean" ? card.is_cluster_buy : clusterCount >= 2;
        var isFast = typeof card.is_fast_filer === "boolean"
          ? card.is_fast_filer
          : (consistent && lag != null && lag <= 7);
        rows.push({
          section: section,
          card: card,
          stats: stats,
          clusterCount: clusterCount,
          isCluster: isCluster,
          isFast: isFast
        });
      });
    });
    rows.sort(function (a, b) {
      var as = a.stats || {};
      var bs = b.stats || {};
      var ae = as.eligible && as.avg_return != null ? 1 : 0;
      var be = bs.eligible && bs.avg_return != null ? 1 : 0;
      if (ae !== be) return be - ae;
      var aa = as.avg_return, ba = bs.avg_return;
      if (aa == null && ba != null) return 1;
      if (ba == null && aa != null) return -1;
      if (aa != null && ba != null && aa !== ba) return ba - aa;
      var aw = as.win_rate, bw = bs.win_rate;
      if (aw != null && bw != null && aw !== bw) return bw - aw;
      var ad = (a.card.performance || {}).days_since_disclosure;
      var bd = (b.card.performance || {}).days_since_disclosure;
      if (ad == null && bd != null) return 1;
      if (bd == null && ad != null) return -1;
      if (ad != null && bd != null && ad !== bd) return ad - bd;
      var al = (a.card.performance || {}).disclosure_lag_days;
      var bl = (b.card.performance || {}).disclosure_lag_days;
      if (al != null && bl != null && al !== bl) return al - bl;
      return String(a.card.id).localeCompare(String(b.card.id));
    });
    var collapsed = [];
    var seen = {};
    rows.forEach(function (row) {
      var card = row.card;
      var perf = card.performance || {};
      var key = [
        row.section.id, card.who || card.entity, cardTicker(card), card.trade_date, card.public_date,
        card.detail || "", card.source_url || "", perf.return_from_trade, perf.return_from_disclosure
      ].join("|");
      if (seen[key] != null) {
        collapsed[seen[key]].dupCount += 1;
        return;
      }
      row.dupCount = 1;
      seen[key] = collapsed.length;
      collapsed.push(row);
    });
    return collapsed;
  }

  function shortDetail(text) {
    return String(text || "").replace(/\s*This filing lists \d+ trades; the newest \d+ are shown\.?\s*$/i, "").trim();
  }

  function freshBuyCard(row) {
    var card = row.card;
    var perf = card.performance || {};
    var ticker = cardTicker(card);
    var article = el("article", "fm-fresh-card");
    article.id = "fresh-" + card.id;
    var title = el("h3", "", (card.who || card.entity || "Filer") + " · $" + ticker);
    article.append(title);
    article.append(el("p", "fm-fresh-who", (row.section.title || row.section.id) + (card.action ? " · " + card.action : "")));
    var detail = shortDetail(card.detail);
    if (detail) article.append(el("p", "fm-fresh-who", detail));
    if (row.dupCount > 1) article.append(el("p", "fm-fresh-who", row.dupCount + " identical filings"));
    var days = perf.days_since_disclosure;
    article.append(el("p", "fm-fresh-dates",
      "Bought " + shortDay(card.trade_date) + " · Disclosed " + shortDay(card.public_date) +
      (days != null ? " (" + days + "d ago)" : "")));
    var lagRow = el("p", "fm-fresh-lag");
    if (perf.disclosure_lag_days != null) lagRow.append(document.createTextNode(perf.disclosure_lag_days + "d lag"));
    var badges = el("span", "fm-fresh-badges");
    if (row.isFast) badges.append(el("span", "chip chip-fast", "Fast Filer"));
    if (row.isCluster) badges.append(el("span", "chip chip-cluster", "Cluster Buy (" + row.clusterCount + "x)"));
    lagRow.append(badges);
    article.append(lagRow);
    var moves = el("dl", "fm-fresh-moves");
    var tradeMove = el("div");
    tradeMove.append(el("dt", "", "Move since trade"));
    tradeMove.append(el("dd", "tone-" + tone(perf.return_from_trade), pct(perf.return_from_trade)));
    var discMove = el("div");
    discMove.append(el("dt", "", "Move since disclosure"));
    discMove.append(el("dd", "tone-" + tone(perf.return_from_disclosure), pct(perf.return_from_disclosure)));
    moves.append(tradeMove);
    moves.append(discMove);
    article.append(moves);
    if (row.stats && row.stats.avg_return != null) {
      article.append(el("p", "fm-fresh-track",
        "Filer track record: avg " + pct(row.stats.avg_return) +
        " · win rate " + winRatePct(row.stats.win_rate) +
        " · " + (row.stats.trade_count != null ? row.stats.trade_count : row.stats.n_scored) + " trades"));
    }
    if (card.source_url) {
      var filing = el("a", "text-btn", "Official filing");
      filing.href = card.source_url;
      filing.target = "_blank";
      filing.rel = "noopener noreferrer";
      article.append(filing);
    }
    article.append(el("p", "story-disclaimer", "Research only, not financial advice. Disclosures are delayed; SIFT places no orders."));
    return article;
  }

  function renderFreshBuys(doc) {
    var host = document.getElementById("fm-fresh-buys");
    var grid = document.getElementById("fm-fresh-buys-grid");
    if (!host || !grid) return;
    host.hidden = false;
    host.querySelectorAll(".fm-fresh-filter").forEach(function (btn) {
      var on = btn.getAttribute("data-fresh-filter") === freshFilter;
      btn.classList.toggle("is-on", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
    clear(grid);
    var rows = freshBuyRows(doc).filter(function (row) {
      if (freshFilter === "fast") return row.isFast;
      if (freshFilter === "cluster") return row.isCluster;
      return true;
    });
    if (!rows.length) {
      grid.append(el("p", "meta", freshFilter === "all"
        ? "No buys were disclosed in the last 5 days."
        : "No freshly disclosed buys match this filter."));
      return;
    }
    var limit = 8;
    rows.slice(0, limit).forEach(function (row) { grid.append(freshBuyCard(row)); });
    if (rows.length > limit) {
      var more = el("button", "tv-showall", "Show all " + rows.length + " freshly disclosed buys");
      more.type = "button";
      more.addEventListener("click", function () {
        rows.slice(limit).forEach(function (row) { grid.append(freshBuyCard(row)); });
        more.remove();
      });
      grid.append(more);
    }
  }

  function renderKey(doc, storiesDoc) {
    var host = document.getElementById("fm-key");
    if (!host) return;
    clear(host);
    host.append(el("h2", "", "Key takeaways"));
    var ul = el("ul");
    var counts = (doc.sections || []).map(function (s) { return s.title + " " + (s.cards || []).length; });
    var total = (doc.sections || []).reduce(function (n, s) { return n + (s.cards || []).length; }, 0);
    ul.append(el("li", "", total + " public disclosures tracked: " + counts.join(" · ") + "."));
    var board = doc.performance && doc.performance.leaderboard;
    var lead = board && board.top && board.top[0];
    if (lead) ul.append(el("li", "", "Leaderboard #1: " + lead.entity + " · average " + pct(lead.avg_return) + " across " + lead.n_scored + " scored trades (win rate " + winRatePct(lead.win_rate) + ")."));
    var nStories = storiesDoc && storiesDoc.stories ? storiesDoc.stories.length : 0;
    ul.append(el("li", "", nStories + " story card" + (nStories === 1 ? "" : "s") + " for the biggest moves in the last 30 days. Each stream shows the latest " + FM_LIMIT + " filings; tap a row to open it."));
    ul.append(el("li", "", "Disclosures are delayed and copying a holding is not copying the result. Research only — SIFT places no orders."));
    host.append(ul);
  }

  function paint(doc, storiesDoc) {
    var root = document.getElementById("fm-root");
    if (!root) return;
    currentDoc = doc;
    currentStories = storiesDoc;
    var traderId = traderIdFromHash();
    var buysHost = document.getElementById("fm-fresh-buys");
    if (traderId) {
      if (buysHost) buysHost.hidden = true;
      renderTrader(root, doc, traderId);
      if (window.siftChrome) window.siftChrome.refresh();
      return;
    }
    renderFreshBuys(doc);
    clear(root);
    var rows = loadFollow();

    var freshHost = document.getElementById("fm-fresh");
    if (freshHost && window.SiftFresh) {
      freshHost.innerHTML = window.SiftFresh.badge(doc.coverage && doc.coverage.retrieved_at, { prefix: "Disclosures" }) +
        (storiesDoc && storiesDoc.as_of ? " " + window.SiftFresh.badge(storiesDoc.as_of, { prefix: "Trade stories" }) : "");
    }
    renderKey(doc, storiesDoc);
    renderStories(root, storiesDoc || { stories: [] });
    renderLeaderboard(root, doc);

    var jump = el("nav", "fm-jump");
    jump.setAttribute("aria-label", "Streams");
    var freshLink = el("a", "", "Freshly Disclosed Buys");
    freshLink.href = "#fm-fresh-buys";
    jump.append(freshLink);
    var storyLink = el("a", "", "Story cards");
    storyLink.href = "#trade-stories";
    jump.append(storyLink);
    var lbLink = el("a", "", "Leaderboard");
    lbLink.href = "#fm-leaderboard";
    jump.append(lbLink);
    doc.sections.forEach(function (section) {
      var link = el("a", "", section.title);
      link.href = "#" + section.id;
      jump.append(link);
    });
    // Insert jump after stories: move node
    root.insertBefore(jump, root.children[1] || null);

    var coverage = el("section", "fold");
    coverage.id = "coverage";
    coverage.setAttribute("data-fold-group", "follow");
    coverage.append(foldHeading("Coverage and freshness", doc.coverage.freshness, "coverage-panel"));
    var coverageBody = el("div", "fold-body");
    coverageBody.id = "coverage-panel";
    var coverageInner = el("div", "fold-inner coverage-box");
    coverageInner.append(el("p", "", doc.coverage.publication_label));
    coverageInner.append(el("p", "", doc.coverage.freshness));
    if (doc.performance && doc.performance.price_source) {
      coverageInner.append(el("p", "", "Prices: " + doc.performance.price_source + ". " + (doc.performance.method || "")));
    }
    var gaps = el("ul", "coverage-gaps");
    (doc.coverage.gaps || []).forEach(function (gap) {
      gaps.append(el("li", "", gap));
    });
    coverageInner.append(gaps);
    coverageBody.append(coverageInner);
    coverage.append(coverageBody);
    root.append(coverage);

    doc.sections.forEach(function (section) {
      var block = el("section", "fold");
      block.id = section.id;
      block.setAttribute("data-fold-group", "follow");
      block.append(foldHeading(section.title, section.summary, section.id + "-panel"));
      var body = el("div", "fold-body");
      body.id = section.id + "-panel";
      var inner = el("div", "fold-inner");
      inner.append(el("p", "stream-blurb", section.blurb));
      var source = el("p", "stream-source");
      source.append(document.createTextNode(section.source_name + ". "));
      var sourceLink = el("a", "", "Source");
      sourceLink.href = section.source_url;
      sourceLink.rel = "noopener noreferrer";
      sourceLink.target = "_blank";
      source.append(sourceLink);
      inner.append(source);
      inner.append(el("p", "stream-lag", "Disclosure lag: " + section.lag));
      var asOf = el("p", "stream-asof");
      if (section.stale) asOf.append(el("span", "chip chip-stale", "Stale"));
      var stamp = section.retrieved_at ? "Retrieved " + String(section.retrieved_at).slice(0, 10) : "";
      var newest = section.as_of ? "Newest record " + section.as_of : "";
      asOf.append(document.createTextNode([newest, stamp, section.stale_note || ""].filter(Boolean).join(" · ")));
      if (asOf.textContent) inner.append(asOf);
      if (section.note) inner.append(el("p", "stream-lag", section.note));
      inner.append(el("p", "fm-nfa", "Not financial advice. Research only. Returns use public daily closes; missing prices are labeled."));

      var groups = new Map();
      (section.cards || []).forEach(function (card) {
        var key = card.entity || card.who;
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(card);
      });
      var groupList = [];
      groups.forEach(function (cards, entity) { groupList.push([entity, cards]); });
      var groupsMount = el("div", "fm-groups");
      inner.append(groupsMount);
      var shownCards = 0, gi = 0;
      function renderGroup(cards, entity) {
        var group = el("div", "entity");
        var head = el("div", "entity-head");
        var h3 = el("h3", "");
        var personLink = el("a", "", entity);
        personLink.href = "#trader=" + encodeURIComponent(personSlug(section.id, cards[0] || { entity: entity, who: entity }));
        h3.append(personLink);
        head.append(h3);
        var tools = el("div", "entity-tools");
        if (linesFor(cards).length) tools.append(copyButton(listText(section, cards, entity + " (" + section.title + ")"), section.id === "funds" ? "Copy filings and weights" : "Copy filings"));
        tools.append(followButton(section, entity, rows));
        head.append(tools);
        group.append(head);
        cards.forEach(function (card) {
          group.append(cardNode(section, card));
        });
        groupsMount.append(group);
        shownCards += cards.length;
      }
      while (gi < groupList.length && (shownCards < FM_LIMIT || gi === 0)) { renderGroup(groupList[gi][1], groupList[gi][0]); gi++; }
      if (gi < groupList.length) {
        var restCount = groupList.slice(gi).reduce(function (n, g) { return n + g[1].length; }, 0);
        var more = el("button", "tv-showall", "Show all " + (section.cards || []).length + " filings (" + restCount + " more)");
        more.type = "button";
        more.addEventListener("click", function () {
          while (gi < groupList.length) { renderGroup(groupList[gi][1], groupList[gi][0]); gi++; }
          more.remove();
        });
        groupsMount.append(more);
      }

      var actions = el("div", "copy-actions");
      var status = el("p", "copy-status");
      status.setAttribute("role", "status");
      if (linesFor(section.cards || []).length) actions.append(copyButton(listText(section), "Copy full disclosure list", status));
      var csv = csvFor(section);
      if (csv) {
        var dl = el("a", "text-btn", "Download CSV");
        dl.href = "data:text/csv;charset=utf-8," + encodeURIComponent(csv);
        dl.download = "sift_follow_money_" + section.id + ".csv";
        actions.append(dl);
      }
      actions.append(status);
      inner.append(actions);
      inner.append(el("p", "how-note", "Disclosure exports are for research. SIFT places no orders. The filing date is when the trade became public."));
      body.append(inner);
      block.append(body);
      root.append(block);
    });

    var follow = el("section", "fold");
    follow.id = "follow-list";
    follow.setAttribute("data-fold-group", "follow");
    follow.append(foldHeading("Follow list", "Saved in this browser only", "follow-list-panel"));
    var followBody = el("div", "fold-body");
    followBody.id = "follow-list-panel";
    var followInner = el("div", "fold-inner");
    followInner.append(el("p", "", "Bookmarks for entities on this page. Nothing is uploaded."));
    var listMount = el("div");
    listMount.id = "follow-list-items";
    followInner.append(listMount);
    followBody.append(followInner);
    follow.append(followBody);
    root.append(follow);
    renderList(listMount);
    if (window.siftChrome) window.siftChrome.refresh();
  }

  function openCardFromHash() {
    var hash = decodeURIComponent(location.hash.slice(1));
    if (!hash || /^(trader=|story-)/.test(hash)) return;
    var target = document.getElementById(hash);
    if (!target) {
      document.querySelectorAll("#fm-root .tv-showall").forEach(function (b) { b.click(); });
      target = document.getElementById(hash);
    }
    if (target && target.tagName === "DETAILS") { target.open = true; target.scrollIntoView(); }
  }

  function scrollToStory() {
    var hash = location.hash.slice(1);
    if (!/^story-[a-z0-9_-]+$/i.test(hash)) return;
    var target = document.getElementById(hash);
    if (target) target.scrollIntoView();
  }

  function renderFollowMoney() {
    var root = document.getElementById("fm-root");
    if (!root) return;
    root.addEventListener("click", function (event) {
      var btn = event.target.closest(".follow-btn");
      if (!btn || !currentDoc) return;
      var id = btn.getAttribute("data-follow-id");
      if (!id) return;
      var saved = loadFollow();
      if (btn.getAttribute("data-follow-remove") === "1" || isFollowed(saved, id)) {
        saved = saved.filter(function (row) { return row.id !== id; });
      } else {
        saved.push({
          id: id,
          label: btn.getAttribute("data-follow-label") || id,
          section: btn.getAttribute("data-follow-section") || ""
        });
      }
      saveFollow(saved);
      paint(currentDoc, currentStories);
    });
    window.addEventListener("hashchange", function () {
      if (currentDoc) {
        paint(currentDoc, currentStories);
        scrollToStory();
        openCardFromHash();
      }
    });
    var freshHost = document.getElementById("fm-fresh-buys");
    if (freshHost) {
      freshHost.addEventListener("click", function (event) {
        var btn = event.target.closest(".fm-fresh-filter");
        if (!btn || !currentDoc) return;
        freshFilter = btn.getAttribute("data-fresh-filter") || "all";
        renderFreshBuys(currentDoc);
      });
    }

    Promise.all([
      fetch(qsVersion(DATA_URL), { cache: "no-store" }).then(function (res) {
        if (!res.ok) throw new Error("HTTP " + res.status);
        return res.json();
      }),
      fetch(qsVersion(STORIES_URL), { cache: "no-store" }).then(function (res) {
        if (!res.ok) return { stories: [], disclaimer: NFA };
        return res.json();
      }).catch(function () { return { stories: [], disclaimer: NFA }; })
    ]).then(function (pair) {
      paint(pair[0], pair[1]);
      scrollToStory();
      openCardFromHash();
    }).catch(function () {
      clear(root);
      root.append(el("p", "fm-error", "The feed could not be loaded. Try again in a minute."));
      var grid = document.getElementById("fm-fresh-buys-grid");
      if (grid) {
        clear(grid);
        grid.append(el("p", "fm-error", "Freshly disclosed buys could not be loaded."));
      }
    });
  }

  window.renderFollowMoney = renderFollowMoney;
})();
