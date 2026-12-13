/* Prompt Library: renders prompts.html from window.SIFT_PROMPTS. Static text only; no network, no storage. */
(function () {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  var DATA = window.SIFT_PROMPTS || { cards: [] };
  var CARDS = Array.isArray(DATA.cards) ? DATA.cards : [];
  var JOBS = ["Audit a strategy", "Research desk", "Paper-trading agent", "Single-idea test"];
  var FILTERS = [
    { label: "All", match: null },
    { label: "Grok Bot", match: ["Grok Bot"] },
    { label: "ChatGPT/Codex", match: ["ChatGPT/Codex"] },
    { label: "Claude Code/Cursor", match: ["Claude Code", "Cursor"] }
  ];
  var current = 0;

  function matches(card, f) {
    if (!f.match) return true;
    var p = card.platforms || [];
    return f.match.some(function (m) { return p.indexOf(m) !== -1; });
  }

  function safeUrl(u) {
    return /^https:\/\//i.test(String(u || "")) ? u : "#";
  }

  function sourceItem(s) {
    var likes = Number(s.likes);
    return "<li>Original: <a href=\"" + esc(safeUrl(s.url)) + "\" rel=\"noopener nofollow\" target=\"_blank\">" +
      esc(s.author) + " on X</a>, " + esc(s.date) + ", " + esc(isFinite(likes) ? likes : "?") + " likes at capture. " +
      esc(s.note) + "</li>";
  }

  function isPointer(card) {
    return card.id === "PL-6";
  }

  function cardHtml(c) {
    var chips = '<div class="pl-chips"><span class="pl-chips-label">Works in:</span>' +
      (c.platforms || []).map(function (p) { return '<span class="pl-chip">' + esc(p) + "</span>"; }).join("");
    if (c.category) chips += '<span class="pl-chip">' + esc(c.category) + "</span>";
    chips += '<span class="pl-badge">' + esc(c.status) + '</span><span class="pl-badge">' + esc(c.paper_status) + "</span></div>";

    var changes = (c.changes || []).map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("");
    var promptBlock;
    if (isPointer(c)) {
      promptBlock = '<p class="pl-plain">' + esc(c.adapted_prompt) + "</p>";
    } else {
      promptBlock = '<pre class="pl-pre" tabindex="0"><code>' + esc(c.adapted_prompt) + "</code></pre>" +
        '<p><button type="button" class="pl-copy" data-copy="' + esc(c.id) + '" aria-live="polite">Copy</button></p>';
    }

    return '<article class="bot-card prompt-card" id="' + esc(c.id) + '" data-job="' + esc(c.job) + '">' +
      '<details class="pl-row"' + (location.hash === "#" + c.id ? " open" : "") + '><summary>' +
      "<h2>" + esc(c.title) + ' <span class="strat-id">' + esc(c.id) + "</span></h2>" +
      '<span class="pl-row-sub">' + esc(c.status) + " · " + esc(c.paper_status) + "</span></summary>" +
      chips +
      "<p><strong>What it does.</strong> " + esc(c.what) + "</p>" +
      '<details class="lb-help"><summary>Why we picked this</summary><p>' + esc(c.why_picked) + "</p></details>" +
      '<details class="lb-help"><summary>Why this could fail</summary><p>' + esc(c.why_fail) + "</p></details>" +
      '<details class="lb-help"><summary>What we changed from the original</summary><ul>' + changes + "</ul></details>" +
      '<details class="lb-help"><summary>Our test</summary><p>' + esc(c.test_plan) + "</p></details>" +
      '<details class="lb-help"><summary>Copy-paste prompt (paper-only version)</summary>' + promptBlock + "</details>" +
      '<ul class="pl-sources">' + (c.sources || []).map(sourceItem).join("") + "</ul>" +
      '<p class="fine pl-card-fine">Likes counted Dec 3, 2026. Popularity is not evidence.</p>' +
      "</details></article>";
  }

  function render() {
    var mount = document.getElementById("pl-mount");
    var count = document.getElementById("pl-count");
    if (!mount) return;
    var f = FILTERS[current];
    var shown = 0;
    var html = "";
    JOBS.forEach(function (job, i) {
      var list = CARDS.filter(function (c) { return c.job === job && matches(c, f); });
      shown += list.length;
      var hid = list.length ? "" : " hidden";
      html += '<h2 class="pl-group" id="pl-job-' + i + '"' + hid + ">" + esc(job) + "</h2>" +
        '<div class="pl-grid" role="list"' + hid + ' aria-labelledby="pl-job-' + i + '">' +
        list.map(function (c) { return cardHtml(c).replace("<article ", '<article role="listitem" '); }).join("") + "</div>";
    });
    mount.innerHTML = html;
    if (count) count.textContent = "Showing " + shown + " of " + CARDS.length;
  }

  function renderFilters() {
    var box = document.getElementById("pl-filters");
    if (!box) return;
    box.innerHTML = FILTERS.map(function (f, i) {
      return '<button type="button" class="pl-filter" data-i="' + i + '" aria-pressed="' + (i === current ? "true" : "false") + '">' + esc(f.label) + "</button>";
    }).join("");
    box.addEventListener("click", function (e) {
      var b = e.target.closest && e.target.closest(".pl-filter");
      if (!b) return;
      current = Number(b.getAttribute("data-i")) || 0;
      Array.prototype.forEach.call(box.querySelectorAll(".pl-filter"), function (x) {
        x.setAttribute("aria-pressed", x === b ? "true" : "false");
      });
      render();
    });
  }

  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "0";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    return ok;
  }

  function flash(btn, text) {
    btn.textContent = text;
    clearTimeout(btn._t);
    btn._t = setTimeout(function () { btn.textContent = "Copy"; }, 2000);
  }

  function copyCard(btn) {
    var id = btn.getAttribute("data-copy");
    var card = CARDS.filter(function (c) { return c.id === id; })[0];
    if (!card) return;
    var text = card.adapted_prompt;
    function fb() { flash(btn, fallbackCopy(text) ? "Copied" : "Copy failed"); }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { flash(btn, "Copied"); }, fb);
    } else {
      fb();
    }
  }

  function init() {
    renderFilters();
    render();
    var mount = document.getElementById("pl-mount");
    if (mount) {
      mount.addEventListener("click", function (e) {
        var b = e.target.closest && e.target.closest(".pl-copy");
        if (b) copyCard(b);
      });
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
