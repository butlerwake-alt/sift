/* Load the forward tracker and optional market desk on the homepage. */
(function () {
  "use strict";

  window.__siftNeoPending = true;

  function byId(id) { return document.getElementById(id); }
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

  function renderResults(board) {
    var list = window.SiftLab.build({
      sift: typeof SIFT !== "undefined" ? SIFT : null,
      neo: board
    });
    window.SiftLabUI.mountHome(byId("paper-bots"), list);
  }

  function finishLoading() {
    window.__siftNeoPending = false;
    var board = window.NEW_EXPERIMENTS;
    var stamp = byId("paper-bots-stamp");
    stamp.textContent = board && board.generated_at
      ? "Tracker updated " + window.prettyEtStamp(board.generated_at)
      : "Experiment update unavailable";

    if (board) renderResults(board);
  }

  function openDeskForHash() {
    var desk = byId("more-desk");
    var target = byId(location.hash.slice(1));
    if (target && desk.contains(target)) desk.open = true;
  }

  function init() {
    openDeskForHash();
    window.addEventListener("hashchange", openDeskForHash);
    renderResults();
    addScript(assetUrl("new_experiments_data.js"), finishLoading, finishLoading);
    onVisible(byId("markets"), function () { addScript(assetUrl("markets.js")); }, "500px 0px");
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
