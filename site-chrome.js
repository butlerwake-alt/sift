/* Shared nav, mobile accordions, and research-only copy. Presentation only. */
(function () {
  "use strict";

  var bound = false;
  var mobileQuery = window.matchMedia("(max-width: 768px)");

  function isMobile() {
    return mobileQuery.matches;
  }

  function reducedMotion() {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function slug(value) {
    var text = String(value || "section").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    return text.slice(0, 48) || "section";
  }

  function setInert(el, on) {
    if (!el) return;
    try {
      el.inert = !!on;
    } catch (err) {
      if (on) el.setAttribute("aria-hidden", "true");
      else el.removeAttribute("aria-hidden");
    }
  }

  function foldButton(fold) {
    return fold.querySelector(":scope > .fold-heading .fold-toggle, :scope > .fold-toggle");
  }

  function foldBody(fold) {
    return fold.querySelector(":scope > .fold-body");
  }

  function closeFold(fold) {
    fold.classList.remove("is-open");
    var btn = foldButton(fold);
    if (btn) btn.setAttribute("aria-expanded", "false");
    if (isMobile()) setInert(foldBody(fold), true);
  }

  function forceOpen(fold) {
    fold.classList.add("is-open");
    var btn = foldButton(fold);
    if (btn) btn.setAttribute("aria-expanded", "true");
    setInert(foldBody(fold), false);
  }

  function openAncestorFolds(fold) {
    var node = fold.parentElement;
    while (node) {
      var ancestor = node.closest ? node.closest(".fold") : null;
      if (!ancestor || ancestor === fold) break;
      forceOpen(ancestor);
      node = ancestor.parentElement;
    }
  }

  function openFold(fold, opts) {
    opts = opts || {};
    openAncestorFolds(fold);
    var group = fold.getAttribute("data-fold-group");
    if (group) {
      document.querySelectorAll('.fold[data-fold-group="' + group + '"]').forEach(function (other) {
        if (other !== fold) closeFold(other);
      });
    }
    forceOpen(fold);
    if (opts.hash && fold.id) {
      if (location.hash !== "#" + fold.id) {
        history.replaceState(null, "", "#" + fold.id);
      }
    }
    if (opts.scroll) {
      fold.scrollIntoView({ block: "start", behavior: reducedMotion() ? "auto" : "smooth" });
    }
  }

  function wrapFoldTitles() {
    var used = {};
    document.querySelectorAll("[data-fold-title]").forEach(function (el) {
      if (el.closest(".fold")) return;
      var title = el.getAttribute("data-fold-title") || "Section";
      var base = el.getAttribute("data-fold-id") || slug(title);
      var id = base;
      var n = 2;
      while (used[id] || document.getElementById(id)) {
        id = base + "-" + n;
        n += 1;
      }
      used[id] = true;
      var fold = document.createElement("section");
      fold.className = "fold";
      fold.id = id;
      fold.setAttribute("data-fold-group", el.getAttribute("data-fold-group") || "page");
      var heading = document.createElement("h2");
      heading.className = "fold-heading";
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "fold-toggle";
      btn.setAttribute("aria-expanded", "false");
      btn.setAttribute("aria-controls", id + "-panel");
      var name = document.createElement("span");
      name.className = "fold-name";
      name.textContent = title;
      var sum = document.createElement("span");
      sum.className = "fold-sum";
      sum.textContent = el.getAttribute("data-fold-sum") || "";
      var chev = document.createElement("span");
      chev.className = "fold-chevron";
      chev.setAttribute("aria-hidden", "true");
      btn.append(name, sum, chev);
      heading.append(btn);
      var body = document.createElement("div");
      body.className = "fold-body";
      body.id = id + "-panel";
      var inner = document.createElement("div");
      inner.className = "fold-inner";
      el.parentNode.insertBefore(fold, el);
      inner.appendChild(el);
      var next = fold.nextElementSibling;
      while (next && next.classList.contains("fold-attach")) {
        var take = next;
        next = next.nextElementSibling;
        inner.appendChild(take);
      }
      body.appendChild(inner);
      fold.append(heading, body);
    });
  }

  function refresh() {
    var mobile = isMobile();
    document.querySelectorAll(".fold").forEach(function (fold) {
      if (!mobile) {
        forceOpen(fold);
        return;
      }
      if (fold.dataset.foldInit === "1") return;
      if (fold.id && location.hash === "#" + fold.id) openFold(fold, { scroll: true });
      else closeFold(fold);
      fold.dataset.foldInit = "1";
    });
    openHashedDrawer();
  }

  function openHashedDrawer() {
    if (!isMobile() || !location.hash) return;
    var target = document.getElementById(location.hash.slice(1));
    if (!target || !target.classList.contains("drawer") || target.dataset.drawerInit === "1") return;
    openDrawer(target, { scroll: true });
    target.dataset.drawerInit = "1";
  }

  function closeDrawers(group, except) {
    document.querySelectorAll('.drawer[data-drawer-group="' + group + '"]').forEach(function (row) {
      if (row === except) return;
      row.classList.remove("is-open");
      var btn = row.querySelector(":scope > .row-toggle");
      if (btn) btn.setAttribute("aria-expanded", "false");
    });
  }

  function openDrawer(row, opts) {
    opts = opts || {};
    var group = row.getAttribute("data-drawer-group");
    if (group) closeDrawers(group, row);
    row.classList.add("is-open");
    var btn = row.querySelector(":scope > .row-toggle");
    if (btn) btn.setAttribute("aria-expanded", "true");
    if (opts.hash && row.id && location.hash !== "#" + row.id) history.replaceState(null, "", "#" + row.id);
    if (opts.scroll) row.scrollIntoView({ block: "start", behavior: reducedMotion() ? "auto" : "smooth" });
  }

  function toggleDrawer(row) {
    if (row.classList.contains("is-open")) {
      row.classList.remove("is-open");
      var btn = row.querySelector(":scope > .row-toggle");
      if (btn) btn.setAttribute("aria-expanded", "false");
      if (row.id && location.hash === "#" + row.id) history.replaceState(null, "", location.pathname + location.search);
      return;
    }
    openDrawer(row, { hash: true });
  }

  function copyText(text) {
    return new Promise(function (resolve, reject) {
      function fallback() {
        var area = document.createElement("textarea");
        area.value = text;
        area.setAttribute("readonly", "");
        area.style.position = "fixed";
        area.style.left = "-999px";
        document.body.appendChild(area);
        area.select();
        try {
          var ok = document.execCommand("copy");
          area.remove();
          if (ok) resolve();
          else reject(new Error("copy"));
        } catch (err) {
          area.remove();
          reject(err);
        }
      }
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(resolve, fallback);
      } else {
        fallback();
      }
    });
  }

  function bind() {
    document.addEventListener("click", function (event) {
      var foldBtn = event.target.closest(".fold-toggle");
      if (foldBtn && isMobile()) {
        var fold = foldBtn.closest(".fold");
        if (!fold) return;
        if (fold.classList.contains("is-open")) {
          closeFold(fold);
          if (fold.id && location.hash === "#" + fold.id) {
            history.replaceState(null, "", location.pathname + location.search);
          }
        } else {
          openFold(fold, { hash: true });
        }
        return;
      }
      var rowBtn = event.target.closest(".row-toggle");
      if (rowBtn && isMobile()) {
        var row = rowBtn.closest(".drawer");
        if (row) toggleDrawer(row);
      }
    });

    var nav = document.querySelector(".site-nav");
    var navBtn = nav && nav.querySelector(".nav-toggle");
    var panel = document.getElementById("site-menu");
    if (nav && navBtn && panel) {
      navBtn.addEventListener("click", function () {
        var open = nav.classList.toggle("is-open");
        navBtn.setAttribute("aria-expanded", open ? "true" : "false");
      });
      panel.addEventListener("click", function (event) {
        if (event.target.closest("a")) {
          nav.classList.remove("is-open");
          navBtn.setAttribute("aria-expanded", "false");
        }
      });
      document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
          nav.classList.remove("is-open");
          navBtn.setAttribute("aria-expanded", "false");
        }
      });
    }

    var topLink = document.querySelector(".to-top");
    if (topLink) {
      var showTop = function () { topLink.classList.toggle("is-on", window.scrollY > 480); };
      window.addEventListener("scroll", showTop, { passive: true });
      showTop();
      topLink.addEventListener("click", function (event) {
        if (reducedMotion()) return;
        event.preventDefault();
        window.scrollTo({ top: 0, behavior: "smooth" });
      });
    }

    window.addEventListener("hashchange", function () {
      if (!isMobile()) return;
      var id = location.hash.slice(1);
      if (!id) return;
      var node = document.getElementById(id);
      if (node && node.classList.contains("fold")) openFold(node, { scroll: true });
      else if (node && node.classList.contains("drawer")) openDrawer(node, { scroll: true });
    });

    if (mobileQuery.addEventListener) {
      mobileQuery.addEventListener("change", function () {
        document.querySelectorAll(".fold").forEach(function (fold) {
          delete fold.dataset.foldInit;
        });
        refresh();
      });
    }
  }

  function currentTheme() {
    return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    try { localStorage.setItem("sift.theme", theme); } catch (err) {}
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "light" ? "#eef2f6" : "#0a1018");
  }

  function mountTheme() {
    var bar = document.querySelector(".nav-bar");
    if (!bar || bar.querySelector(".theme-toggle")) return;
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "theme-toggle";
    function paint() {
      var light = currentTheme() === "light";
      btn.textContent = light ? "Dark" : "Light";
      btn.setAttribute("aria-label", light ? "Switch to dark theme" : "Switch to light theme");
    }
    if (!document.documentElement.getAttribute("data-theme")) applyTheme("dark");
    paint();
    btn.addEventListener("click", function () {
      applyTheme(currentTheme() === "light" ? "dark" : "light");
      paint();
    });
    var toggle = bar.querySelector(".nav-toggle");
    bar.insertBefore(btn, toggle || null);
  }

  function gateVideos() {
    var on = !!(window.SIFT_CONFIG && window.SIFT_CONFIG.SHOW_VIDEOS === true);
    document.querySelectorAll("[data-videos-nav], .videos-gate").forEach(function (node) {
      if (on) node.removeAttribute("hidden");
      else node.setAttribute("hidden", "");
    });
    var offNote = document.getElementById("videos-off");
    if (offNote) offNote.hidden = on;
    if (on && window.renderVideos) window.renderVideos();
  }

  function pageKind() {
    var path = (location.pathname.split("/").pop() || "index.html").toLowerCase();
    if (!path || path === "") path = "index.html";
    return path;
  }

  function navLink(href, label, opts) {
    opts = opts || {};
    var cur = opts.current ? ' aria-current="page"' : "";
    var cls = opts.cta ? ' class="nav-cta"' : "";
    var nav = opts.nav ? ' data-nav="' + opts.nav + '"' : "";
    return "<a href=\"" + href + "\"" + cls + nav + cur + ">" + label + "</a>";
  }

  function normalizeSiteNav() {
    var panel = document.getElementById("site-menu");
    if (!panel || panel.dataset.siftNav === "1") return;
    var page = pageKind();
    var hash = location.hash || "";
    var onDash = page === "index.html" && (hash === "" || hash === "#top" || hash === "#home-hero" || hash === "#paper-bots" || hash === "#forward-tests");
    var onBots = page === "bots.html" || page === "strategy.html" || (page === "index.html" && (hash === "#leaderboard" || hash === "#lab-strategies" || hash === "#board"));
    var onBacktests = page === "research.html";
    var onFollow = page === "follow_money.html" || (page === "index.html" && hash === "#winners");
    var primary = [
      { href: "index.html", label: "Dashboard", on: onDash },
      { href: "bots.html", label: "Paper Bots", on: onBots },
      { href: "research.html", label: "Backtests", on: onBacktests },
      { href: "follow_money.html", label: "Follow the Money", on: onFollow }
    ];
    var more = [
      { href: "small-cap-alerts.html", label: "Small-Cap Alerts", on: page === "small-cap-alerts.html" },
      { href: "news.html", label: "XRP News", on: page === "news.html" },
      { href: "memescan.html", label: "Meme Coins", on: page === "memescan.html", cta: true },
      { href: "updates.html", label: "Updates", on: page === "updates.html" },
      { href: "scoreboard.html", label: "Scoreboard", on: page === "scoreboard.html" },
      { href: "index.html#leaderboard", label: "Forward tests", on: page === "index.html" && (hash === "#leaderboard" || hash === "#forward-tests" || hash === "#board") },
      { href: "prompts.html", label: "Prompt Library", on: page === "prompts.html" },
      { href: "qqqi.html", label: "QQQ vs QQQI", on: page === "qqqi.html" },
      { href: "index.html#markets", label: "Markets", on: page === "index.html" && hash === "#markets" },
      { href: "videos.html", label: "Videos", videos: true },
      { href: "methodology.html", label: "Methodology", on: page === "methodology.html" },
      { href: "disclaimer.html", label: "Disclaimer", on: page === "disclaimer.html" }
    ];
    var moreOpen = more.some(function (m) { return m.on; });
    var html = primary.map(function (p) {
      return navLink(p.href, p.label, { current: p.on, cta: p.cta, nav: p.nav });
    }).join("");
    html += '<details class="nav-more"' + (moreOpen ? " open" : "") + '><summary>More</summary><div class="nav-more-panel">';
    more.forEach(function (m) {
      if (m.videos) html += '<a href="' + m.href + '" data-videos-nav hidden>' + m.label + "</a>";
      else html += navLink(m.href, m.label, { current: !!m.on, cta: !!m.cta, nav: m.nav });
    });
    html += "</div></details>";
    panel.innerHTML = html;
    panel.dataset.siftNav = "1";
  }

  function normalizeTabbar() {
    var bar = document.querySelector(".tabbar");
    if (!bar) return;
    var page = pageKind();
    var hash = location.hash || "";
    var onDash = page === "index.html" && (hash === "" || hash === "#top" || hash === "#home-hero" || hash === "#paper-bots" || hash === "#forward-tests");
    var onBots = page === "bots.html" || page === "strategy.html" || (page === "index.html" && (hash === "#leaderboard" || hash === "#lab-strategies" || hash === "#board"));
    var onBacktests = page === "research.html";
    var onFollow = page === "follow_money.html" || (page === "index.html" && hash === "#winners");
    function tab(href, label, on) {
      return '<a href="' + href + '"' + (on ? ' aria-current="page"' : "") + "><span>" + label + "</span></a>";
    }
    bar.innerHTML =
      tab("index.html", "Dashboard", onDash) +
      tab("bots.html", "Bots", onBots) +
      tab("research.html", "Backtests", onBacktests) +
      tab("follow_money.html", "Money", onFollow) +
      '<a href="#site-menu" class="tab-more"><span>More</span></a>';
    var more = bar.querySelector(".tab-more");
    if (more) {
      more.setAttribute("aria-expanded", "false");
      more.setAttribute("aria-controls", "site-menu");
      function setMoreOpen(open) {
        var nav = document.querySelector(".site-nav");
        var btn = nav && nav.querySelector(".nav-toggle");
        var details = document.querySelector(".nav-more");
        if (!nav) return;
        nav.classList.toggle("is-open", open);
        if (btn) btn.setAttribute("aria-expanded", open ? "true" : "false");
        if (details) details.open = true;
        more.setAttribute("aria-expanded", open ? "true" : "false");
      }
      more.addEventListener("click", function (event) {
        event.preventDefault();
        event.stopPropagation();
        var nav = document.querySelector(".site-nav");
        setMoreOpen(!(nav && nav.classList.contains("is-open")));
      });
      document.addEventListener("click", function (event) {
        var nav = document.querySelector(".site-nav");
        if (!nav || !nav.classList.contains("is-open")) return;
        if (event.target.closest("#site-menu") || event.target.closest(".tab-more")) return;
        setMoreOpen(false);
      });
      document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") setMoreOpen(false);
      });
    }
  }

  function normalizeFooter() {
    var foot = document.querySelector(".footer-nav");
    if (!foot || foot.dataset.siftFoot === "1") return;
    foot.innerHTML =
      '<a href="index.html">Dashboard</a>' +
      '<a href="bots.html">Paper Bots</a>' +
      '<a href="research.html">Backtests</a>' +
      '<a href="follow_money.html">Follow the Money</a>' +
      '<a href="scoreboard.html">Scoreboard</a>' +
      '<a href="index.html#winners">Trade stories</a>' +
      '<a href="small-cap-alerts.html">Small-Cap Alerts</a>' +
      '<a href="news.html">XRP News</a>' +
      '<a href="memescan.html">Meme Coins</a>' +
      '<a href="updates.html">Updates</a>' +
      '<a href="prompts.html">Prompt Library</a>' +
      '<a href="qqqi.html">QQQ vs QQQI</a>' +
      '<a href="index.html#markets">Markets</a>' +
      '<a href="methodology.html">Methodology</a>' +
      '<a href="disclaimer.html">Disclaimer</a>' +
      '<a href="videos.html" data-videos-nav hidden>Videos</a>';
    foot.dataset.siftFoot = "1";
  }

  function init() {
    normalizeSiteNav();
    normalizeTabbar();
    normalizeFooter();
    wrapFoldTitles();
    mountTheme();
    gateVideos();
    if (!bound) {
      bind();
      bound = true;
    }
    refresh();
  }

  window.siftChrome = {
    refresh: refresh,
    wrap: function () {
      wrapFoldTitles();
      refresh();
    },
    copyText: copyText,
    normalizeSiteNav: normalizeSiteNav
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
