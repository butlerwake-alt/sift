/* today.js: the "Today on SIFT" dashboard. Reads the site's real data files only
   (data.js, data/home_experiments.json, data/desk_view.js, data/btc_conditions.json). Paper only. */
(function () {
  "use strict";
  function byId(id) { return document.getElementById(id); }
  function q() { var t = document.querySelector('script[src*="home.js"]'); return t && t.src.indexOf("?") >= 0 ? t.src.slice(t.src.indexOf("?")) : ""; }
  function getJson(u) { return fetch(u).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }); }
  function addScript(src) { return new Promise(function (res) { var s = document.createElement("script"); s.src = src; s.async = true; s.onload = function () { res(true); }; s.onerror = function () { res(false); }; document.head.appendChild(s); }); }
  function li(html) { return '<div class="tv-li"><i></i><span>' + html + "</span></div>"; }

  function paintDeskView(dv) {
    if (!dv) return;
    var E = TV.esc;
    if (dv.asOf || dv.lastUpdatedET) byId("tv-asof").innerHTML = "Marks as of " + E(dv.asOf || "") + '<br><span class="sep"></span>Updated ' + E(dv.lastUpdatedET || "");
    var rg = dv.regime || {};
    function rl(s) { return String(s || "").replace(/_/g, "-"); }
    if (rg.stock) { byId("tv-reg-stock").textContent = "Stocks " + rl(rg.stock); byId("tv-reg-stock").hidden = false; }
    if (rg.crypto) { byId("tv-reg-crypto").textContent = "Crypto " + rl(rg.crypto); byId("tv-reg-crypto").hidden = false; }
    byId("tv-tick").innerHTML = (dv.ticker || []).length ? '<div class="lb">Closes<span style="font-weight:600;text-transform:none;letter-spacing:0">daily</span></div>' + dv.ticker.map(function (t) {
      return '<span class="tv-tk"><b>' + E(t.sym) + '</b><span class="tv-num">' + Number(t.px).toLocaleString("en-US", { maximumFractionDigits: 2 }) + '</span><span class="' + (t.chg > 0 ? "up" : t.chg < 0 ? "dn" : "fl") + '">' + (t.chg > 0 ? "+" : t.chg < 0 ? "−" : "") + Math.abs(t.chg).toFixed(2) + "%</span>" + TV.spark(t.spark, 44, 16, t.chg >= 0 ? "#067647" : "#c0162c") + "</span>";
    }).join("") : "";
  }

  function paintRows(summary) {
    if (!window.SiftScore || !window.TV) return;
    var E = TV.esc;
    var sift = typeof SIFT !== "undefined" ? SIFT : null;
    var rows = TV.decorate(SiftScore.collect(sift, summary, { noMeme: true }));
    var ranked = rows.filter(function (r) { return r.ret != null; });
    if (!ranked.length) return;
    var elig = ranked.filter(function (r) { return r.label === "eligible"; });
    var early = ranked.filter(function (r) { return r.early; }).length;
    var beat = ranked.filter(function (r) { return r.beat === true; }).length;
    var byRet = ranked.slice().sort(function (x, y) { return y.ret - x.ret; });
    var topE = elig.slice().sort(function (x, y) { return y.ret - x.ret; })[0];
    var topAny = byRet[0], worst = byRet[byRet.length - 1];
    var k = [];
    k.push("<li><b>" + ranked.length + " paper strategies</b> tracked: " + elig.length + " Eligible, " + (ranked.length - elig.length) + " Research-only. " + early + " of " + ranked.length + " are under 90 days old, so none is proven.</li>");
    if (topE) k.push("<li>Best Eligible: <b>" + E(topE.cleanName) + "</b> " + TV.pct(topE.ret) + " in " + topE.days + " days (benchmark " + TV.pct(topE.benchRet) + ")." + (topAny && topAny.id !== topE.id ? " Highest overall: <b>" + E(topAny.cleanName) + "</b> " + TV.pct(topAny.ret) + ", " + topAny.label.replace("-", " ") + "." : "") + "</li>");
    k.push("<li>" + beat + " of " + ranked.length + " beat their benchmark so far. Forward paper results, not advice.</li>");
    byId("tv-key").innerHTML = "<h2>Key takeaways</h2><ul>" + k.join("") + "</ul>";
    byId("tv-top").innerHTML = byRet.slice(0, 5).map(function (r, i) { return TV.row(r, i); }).join("");
    byId("tv-top-fallback").hidden = true;
    var neo = (summary && summary.strategies) || [];
    var inv = neo.filter(function (s) { return /invested/i.test(s.status || ""); }).length;
    var inc = neo.filter(function (s) { return /cash/i.test(s.status || ""); }).length;
    byId("tv-bots").innerHTML = li("<b>" + inv + "</b> invested, <b>" + inc + "</b> in cash, " + (neo.length - inv - inc) + " collecting trades or waiting on data.") +
      (topAny ? li("Highest: " + E(topAny.cleanName) + ' <span class="tv-num ' + TV.tone(topAny.ret) + '">' + TV.pct(topAny.ret) + "</span>") : "") +
      (worst ? li("Lowest: " + E(worst.cleanName) + ' <span class="tv-num ' + TV.tone(worst.ret) + '">' + TV.pct(worst.ret) + "</span>") : "");
  }

  function paintConditions(cond) {
    if (!cond || cond.composite == null) return;
    var E = TV.esc, g = cond.direction || {};
    byId("tv-cond").innerHTML = li('Score <b class="tv-num">' + Number(cond.composite).toFixed(1) + "</b> · " + E(cond.band || "") + (cond.n_inputs ? " (" + cond.n_extreme + " of " + cond.n_inputs + " inputs extreme)" : "")) +
      (g.label ? li("Direction guide: <b>" + E(g.label) + "</b>. " + E(g.caption || "")) : "") +
      (cond.btc ? li("BTC " + TV.money(cond.btc.price) + ", " + cond.btc.days_since_ath + " days since the high of " + TV.money(cond.btc.ath) + ".") : "") +
      li('<a href="bear-lab.html" style="text-decoration:underline">Bear Lab →</a> current conditions and the selected paper strategy.');
  }

  function init() {
    if (!window.TV) return;
    var v = q();
    getJson("data/home_experiments.json" + v).then(function (summary) {
      if (summary && summary.schema === 1 && Array.isArray(summary.strategies)) paintRows(summary);
    });
    getJson("data/btc_conditions.json").then(paintConditions);
    addScript("data/desk_view.js" + v).then(function () { paintDeskView(window.DESK_VIEW); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
