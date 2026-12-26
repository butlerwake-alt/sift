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
    if (dv.asOf || dv.lastUpdatedET) byId("tv-asof").innerHTML = "Dashboard date · " + E(dv.asOf || "") + '<br><span class="sep"></span>Updated ' + E(dv.lastUpdatedET || "");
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
    var matched = ranked.filter(r => Number.isFinite(r.ret) && Number.isFinite(r.benchRet));
    var beat = matched.filter(r => r.ret > r.benchRet).length;
    var early = ranked.filter(r => r.early).length;
    var byRet = ranked.slice().sort(function (x, y) { return y.ret - x.ret; });
    var topAny = byRet[0], worst = byRet[byRet.length - 1];
    var key = byId("tv-key");
    key.setAttribute("aria-label", "Forward paper results");
    key.innerHTML = '<h2>Forward paper results</h2><div style="font-size:.88rem;line-height:1.5">' +
      (matched.length ? '<b>' + beat + ' of ' + matched.length + '</b> beat their benchmark' : 'Benchmark comparisons pending') +
      ' · <a href="scoreboard.html">Compare strategies →</a><br><small>' +
      ranked.length + ' with returns · ' + early + ' under 90 days' +
      (matched.length < ranked.length ? ' · ' + (ranked.length - matched.length) + ' without a benchmark' : '') +
      '</small></div>';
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

  // Bear Lab quotes returns in percentage points. Keep each account on its own clock.
  function paintMarkets(data) {
    var cards = ["SPY", "BTC"].map(function (symbol) {
      var m = data && data[symbol];
      var f = m && m.Selector && m.Selector.Forward;
      var title = symbol === "SPY" ? "US stocks · SPY" : "Bitcoin · BTC";
      var stamp = m && Date.parse(m.asof + "T00:00:00Z");
      var age = Math.floor(Date.now() / 86400000) - stamp / 86400000;
      if (!m || !Number.isFinite(age) || age < 0 || ![m.close,m.sma20,m.sma200].every(x => Number.isFinite(x) && x > 0)) {
        return '<div><b>' + title + '</b><br>Market data unavailable</div>';
      }
      var date = new Date(stamp).toLocaleDateString("en-US", {month:"short", day:"numeric", year:"numeric", timeZone:"UTC"});
      var lag = age > (symbol === "SPY" ? 4 : 1);
      function vs(avg) { return m.close > avg ? "above" : m.close < avg ? "below" : "at"; }
      var trend = vs(m.sma20) === vs(m.sma200) ? vs(m.sma20) + " the 20- and 200-day averages" :
        vs(m.sma20) + " the 20-day average, " + vs(m.sma200) + " the 200-day";
      var account = "Paper results pending";
      if (f && f.end === m.asof && Number.isFinite(f.net) && Number.isFinite(f.hold)) {
        account = '<b>' + (f.halted ? "Halted" : TV.esc(f.exposure || "Paper account")) + '</b> · ' +
          TV.pct(f.net / 100) + ' vs ' + TV.pct(f.hold / 100) + ' benchmark';
      }
      return '<div style="padding:.65rem .8rem;border:1px solid var(--line);border-radius:10px;background:var(--panel)">' +
        '<small>' + title + ' · ' + (lag ? '<strong>Delayed · </strong>' : '') + date + '</small><br>' +
        '<b>' + TV.esc(m.condition || "Trend") + '</b> · Close ' + trend + '<br>' + account + '</div>';
    });
    var box = document.createElement("section");
    box.className = "tv-key";
    box.innerHTML = '<h2>Bear Lab · Market conditions</h2><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr));gap:.5rem;font-size:.86rem;line-height:1.5">' +
      cards.join("") + '</div><div style="margin-top:.4rem;font-size:.8rem">Paper returns since inception · Benchmarks started with 10% in each respective asset and 90% cash. <a href="bear-lab.html">See rules and balances →</a></div>';
    byId("tv-key").before(box);
  }

  function init() {
    if (!window.TV) return;
    var v = q();
    getJson("bear-lab.json").then(paintMarkets);
    getJson("data/home_experiments.json" + v).then(function (summary) {
      if (summary && summary.schema === 1 && Array.isArray(summary.strategies)) paintRows(summary);
    });
    getJson("data/btc_conditions.json").then(paintConditions);
    addScript("data/desk_view.js" + v).then(function () { paintDeskView(window.DESK_VIEW); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
