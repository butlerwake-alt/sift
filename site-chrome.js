/* Shared nav (every section a visible tab), mobile accordions, and research-only copy. Presentation only. */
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
    // Never make an open section inert (an inert body cannot be tapped and reads as empty in Safari).
    if (on) {
      var owner = el.parentElement && el.parentElement.closest ? el.parentElement.closest(".fold") : null;
      if (owner && owner.classList.contains("is-open")) on = false;
    }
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

  // Keep inert in step with the open state, whatever code opened or closed the section,
  // and clear inert inside any <details> the reader opens.
  function syncFoldInert(fold) {
    var body = foldBody(fold);
    if (!body) return;
    var open = fold.classList.contains("is-open") || !isMobile();
    if (open && body.inert) setInert(body, false);
    else if (!open && isMobile() && !body.inert) setInert(body, true);
  }

  function watchInert() {
    if (watchInert.done) return;
    watchInert.done = true;
    if (typeof MutationObserver === "function") {
      new MutationObserver(function (records) {
        records.forEach(function (rec) {
          var t = rec.target;
          if (t && t.classList && t.classList.contains("fold")) syncFoldInert(t);
        });
      }).observe(document.documentElement, { subtree: true, attributes: true, attributeFilter: ["class"] });
    }
    document.addEventListener("toggle", function (event) {
      var d = event.target;
      if (!d || d.tagName !== "DETAILS" || !d.open) return;
      var node = d;
      while (node) {
        if (node.inert) {
          var f = node.parentElement && node.parentElement.closest ? node.parentElement.closest(".fold") : null;
          if (!f || f.classList.contains("is-open") || !isMobile()) setInert(node, false);
        }
        node = node.parentElement;
      }
    }, true);
  }

  function refresh() {
    watchInert();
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
    document.querySelectorAll(".fold").forEach(syncFoldInert);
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

  function mountTheme() {
    document.documentElement.setAttribute("data-theme", "light");
    try {
      localStorage.removeItem("sift.theme");
      localStorage.removeItem("theme");
      localStorage.removeItem("color-scheme");
    } catch (err) {}
    document.querySelectorAll(".theme-toggle").forEach(function (node) { node.remove(); });
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", "#f7f8fa");
  }

  function isStandalone() {
    return window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  }

  function shareUrl() {
    try {
      return new URL("launch/", location.href).href;
    } catch (err) {
      return "https://butlerwake-alt.github.io/sift/launch/";
    }
  }

  function sharePayload() {
    return {
      title: "SIFT",
      text: "SIFT — stocks and crypto paper-trading research. Simulated money only.",
      url: shareUrl()
    };
  }

  function shareSift() {
    var payload = sharePayload();
    if (navigator.share) {
      return navigator.share(payload).catch(function () {});
    }
    return copyText(payload.url).then(function () {
      var btn = document.querySelector(".nav-share");
      if (!btn) return;
      var prev = btn.textContent;
      btn.textContent = "Copied";
      setTimeout(function () { btn.textContent = prev; }, 1400);
    });
  }

  function mountShare() {
    var bar = document.querySelector(".tv-bar") || document.querySelector(".nav-bar");
    if (!bar || bar.querySelector(".nav-share")) return;
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = bar.classList.contains("tv-bar") ? "nav-share tv-share" : "nav-share";
    btn.textContent = "Share";
    btn.setAttribute("aria-label", "Share SIFT");
    btn.addEventListener("click", function () { shareSift(); });
    var toggle = bar.querySelector(".nav-toggle");
    bar.insertBefore(btn, toggle || null);
  }

  function iosLike() {
    var ua = navigator.userAgent || "";
    return /iPad|iPhone|iPod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  }

  function mountInstallPrompt() {
    if (isStandalone() || document.getElementById("sift-install")) return;
    var dismissed = false;
    try { dismissed = localStorage.getItem("sift.installDismissed") === "1"; } catch (err) {}
    if (dismissed) return;

    var deferred = null;
    window.addEventListener("beforeinstallprompt", function (event) {
      event.preventDefault();
      deferred = event;
      showInstall(true);
    });

    function showInstall(androidReady) {
      if (document.getElementById("sift-install")) return;
      var card = document.createElement("aside");
      card.id = "sift-install";
      card.className = "sift-install";
      card.setAttribute("role", "dialog");
      card.setAttribute("aria-label", "Install SIFT");
      var how = androidReady
        ? "Add SIFT to your home screen for a full-screen research desk."
        : iosLike()
          ? "On iPhone: tap Share, then Add to Home Screen."
          : "Install SIFT from your browser menu for a standalone app.";
      card.innerHTML =
        '<div class="sift-install-row">' +
        '<img src="icon-192.png" width="44" height="44" alt="">' +
        "<div><strong>Install SIFT</strong><p>" + how + "</p></div>" +
        '<button type="button" class="sift-install-close" aria-label="Dismiss">✕</button>' +
        "</div>" +
        '<div class="sift-install-actions"></div>';
      var actions = card.querySelector(".sift-install-actions");
      if (androidReady) {
        var installBtn = document.createElement("button");
        installBtn.type = "button";
        installBtn.className = "sift-install-primary";
        installBtn.textContent = "Install";
        installBtn.addEventListener("click", function () {
          if (!deferred) return;
          deferred.prompt();
          deferred.userChoice.finally(function () {
            deferred = null;
            dismiss(true);
          });
        });
        actions.appendChild(installBtn);
      }
      var shareBtn = document.createElement("button");
      shareBtn.type = "button";
      shareBtn.textContent = "Share SIFT";
      shareBtn.addEventListener("click", function () { shareSift(); });
      actions.appendChild(shareBtn);
      card.querySelector(".sift-install-close").addEventListener("click", function () { dismiss(true); });
      document.body.appendChild(card);
    }

    function dismiss(persist) {
      var card = document.getElementById("sift-install");
      if (card) card.remove();
      if (persist) {
        try { localStorage.setItem("sift.installDismissed", "1"); } catch (err) {}
      }
    }

    // iOS / browsers without beforeinstallprompt: show a discreet tip once.
    if (iosLike() && !dismissed) {
      setTimeout(function () { showInstall(false); }, 1800);
    }
  }

  function mountFreshness() {
    if (document.getElementById("sift-freshness")) return;
    var main = document.getElementById("main") || document.querySelector("main");
    if (!main) return;
    var note = document.createElement("p");
    note.id = "sift-freshness";
    note.className = "sift-freshness";
    note.setAttribute("role", "status");
    note.hidden = true;
    function paint() {
      var online = navigator.onLine;
      if (!online) {
        note.hidden = false;
        note.dataset.state = "offline";
        note.innerHTML = "<strong>Offline</strong><span>Cached pages may load, but market and paper marks are not current until you reconnect.</span>";
        return;
      }
      note.hidden = true;
      note.removeAttribute("data-state");
      note.textContent = "";
    }
    paint();
    window.addEventListener("online", paint);
    window.addEventListener("offline", paint);
    main.insertBefore(note, main.firstChild);
  }

  function registerServiceWorker() {
    if (!("serviceWorker" in navigator)) return;
    var swUrl = "sw.js";
    // If this page was already controlled, a later controllerchange means a new
    // version took over; reload once so the page shows the new files.
    var hadController = !!navigator.serviceWorker.controller;
    var reloading = false;
    navigator.serviceWorker.addEventListener("controllerchange", function () {
      if (!hadController || reloading) {
        hadController = true;
        return;
      }
      reloading = true;
      window.location.reload();
    });
    navigator.serviceWorker.register(swUrl, { updateViaCache: "none" }).then(function (reg) {
      var check = function () { try { reg.update().catch(function () {}); } catch (e) {} };
      check();
      document.addEventListener("visibilitychange", function () {
        if (document.visibilityState === "visible") check();
      });
    }).catch(function () {});
  }

  mountTheme();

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

  // Every section is a visible tab: no "More" dropdown and no bottom bar (Brian, Dec 13 2026).
  // Order: the five primary sections first (same order as before), each followed by its related pages.
  var SITE_TABS = [
    { href: "index.html", label: "Dashboard", page: "index.html" },
    { href: "bots.html", label: "Paper Bots", page: "bots.html", also: ["strategy.html"] },
    { href: "scoreboard.html", label: "Scoreboard", page: "scoreboard.html" },
    { href: "desk.html", label: "Live View", page: "desk.html" },
    { href: "rejected.html", label: "Rejected", page: "rejected.html" },
    { href: "tests.html", label: "Every Test", page: "tests.html" },
    { href: "qqqi.html", label: "QQQ vs QQQI", page: "qqqi.html" },
    { href: "research.html", label: "Backtests", page: "research.html" },
    { href: "desk/", label: "Research Desk", page: "desk" },
    { href: "prompts.html", label: "Prompt Library", page: "prompts.html" },
    { href: "methodology.html", label: "Methodology", page: "methodology.html" },
    { href: "conditions.html", label: "Bitcoin conditions", page: "conditions.html" },
    { href: "index.html#markets", label: "Markets" },
    { href: "memescan.html", label: "Meme Coins", page: "memescan.html" },
    { href: "news.html", label: "XRP News", page: "news.html" },
    { href: "small-cap-alerts.html", label: "Small-Cap Alerts", page: "small-cap-alerts.html" },
    { href: "buy-signals.html", label: "Buy Signals", page: "buy-signals.html", also: ["buy-signal.html"] },
    { href: "follow_money.html", label: "Follow the Money", page: "follow_money.html" },
    { href: "updates.html", label: "Updates", page: "updates.html" },
    { href: "leverage.html", label: "Leverage Lab", page: "leverage.html" },
    { href: "videos.html", label: "Videos", page: "videos.html", videos: true },
    { href: "disclaimer.html", label: "Disclaimer", page: "disclaimer.html" }
  ];

  function tabsHtml(page) {
    return SITE_TABS.map(function (t) {
      var on = t.page === page || (t.also && t.also.indexOf(page) >= 0);
      return '<a href="' + t.href + '"' + (on ? ' aria-current="page"' : "") + (t.videos ? " data-videos-nav hidden" : "") + ">" + t.label + "</a>";
    }).join("");
  }

  // Builds the shared light header (brand row + every section as a tab) and hides the old
  // static header. The static header stays in each page's HTML as a no-JS fallback.
  function normalizeSiteNav() {
    if (document.getElementById("tv-mast")) return;
    var page = pageKind();
    var head = document.createElement("header");
    head.className = "tv-mast";
    head.id = "tv-mast";
    head.innerHTML =
      '<div class="tv-bar"><a class="tv-brand" href="index.html"><img src="icon-192.png" alt="" width="26" height="26">SIFT</a>' +
      '<span class="tv-tag">Paper trading · simulated</span><span class="tv-spacer"></span></div>' +
      '<nav class="tv-tabs" aria-label="All sections">' + tabsHtml(page) + "</nav>";
    var skip = document.querySelector(".skip-link");
    if (skip && skip.parentNode === document.body) document.body.insertBefore(head, skip.nextSibling);
    else document.body.insertBefore(head, document.body.firstChild);
    document.documentElement.classList.add("sift-tv-chrome");
    var panel = document.getElementById("site-menu");
    if (panel) panel.dataset.siftNav = "1";
  }

  // The old bottom tab bar (Home, Follow, Bots, Backtests, More) is retired: every section
  // is already a visible tab at the top, so the bar is hidden on every page.
  function normalizeTabbar() {
    document.querySelectorAll(".tabbar").forEach(function (bar) { bar.hidden = true; });
  }

  function normalizeFooter() {
    var foot = document.querySelector(".footer-nav");
    if (!foot || foot.dataset.siftFoot === "1") return;
    foot.innerHTML =
      '<a href="index.html">Home</a>' +
      '<a href="follow_money.html">Follow the Money</a>' +
      '<a href="bots.html">Paper Bots</a>' +
      '<a href="prompts.html">Prompt Library</a>' +
      '<a href="memescan.html">Meme Coins</a>' +
      '<a href="news.html">XRP News</a>' +
      '<a href="small-cap-alerts.html">Small-Cap Alerts</a>' +
      '<a href="buy-signals.html">Buy Signals</a>' +
      '<a href="scoreboard.html">Scoreboard</a>' +
      '<a href="index.html#leaderboard">Strategies</a>' +
      '<a href="research.html">Backtests</a>' +
      '<a href="desk.html">Live View</a>' +
      '<a href="leverage.html">Leverage Lab</a>' +
      '<a href="rejected.html">Rejected</a>' +
      '<a href="tests.html">Every Test</a>' +
      '<a href="conditions.html">Bitcoin conditions</a>' +
      '<a href="qqqi.html">QQQ vs QQQI</a>' +
      '<a href="index.html#markets">Markets</a>' +
      '<a href="updates.html">Updates</a>' +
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
    mountShare();
    mountInstallPrompt();
    mountFreshness();
    registerServiceWorker();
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
    normalizeSiteNav: normalizeSiteNav,
    shareSift: shareSift
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
