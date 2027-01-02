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
    byId("tv-tick").innerHTML = (dv.ticker || []).length ? '<div class="lb">Closes<span style="font-weight:600;text-transform:none;letter-spacing:0">daily</span></div>' + dv.ticker.map(function (t) {
      return '<span class="tv-tk"><b>' + E(t.sym) + '</b><small>' + E(t.d ? new Date(t.d+"T00:00:00Z").toLocaleDateString("en-US",{month:"short",day:"numeric",timeZone:"UTC"}) : "Date unavailable") + '</small><span class="tv-num">' + Number(t.px).toLocaleString("en-US", { maximumFractionDigits: t.px < 1 ? 4 : 2 }) + '</span><span class="' + (t.chg > 0 ? "up" : t.chg < 0 ? "dn" : "fl") + '">' + (t.chg > 0 ? "+" : t.chg < 0 ? "−" : "") + Math.abs(t.chg).toFixed(2) + "%</span>" + TV.spark(t.spark, 44, 16, t.chg >= 0 ? "#067647" : "#c0162c") + "</span>";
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

  // Bear Lab stores percentage points. Historical matches never change the forward positions.
  function paintMarkets(data, readings) {
    const box = document.createElement("section");
    box.id = "market-match";
    box.setAttribute("aria-labelledby","match-title");
    const conditions = ["Uptrend","Downtrend","Failed rally","Mixed"];
    const pct = v => Number.isFinite(v) ? TV.pct(v/100) : "—";
    const date = iso => new Date(iso+"T00:00:00Z").toLocaleDateString("en-US",{month:"short",day:"numeric",year:"numeric",timeZone:"UTC"});
    box.innerHTML = `<style>
      #market-match{scroll-margin-top:90px;background:#fff;border:1px solid #d7e1ea;border-radius:16px;margin:14px 0;padding:clamp(12px,2vw,22px);color:#182f47;font:500 14px/1.45 var(--sans)}
      #market-match h2{font:800 1.4rem/1.2 var(--sans);margin:0;letter-spacing:-.035em;text-transform:none;color:#14283e}
      #market-match .match-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
      #market-match select{background:white;border:1px solid #bccbd9;border-radius:8px;color:#183654;padding:8px;font:600 16px var(--sans);max-width:100%}
      #market-match .match-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,20rem),1fr));gap:10px;margin:12px 0}
      #market-match .match-card{padding:12px;border-radius:10px;background:#f3f7fb;font-variant-numeric:tabular-nums}
      #market-match .match-result{font-size:1.06rem;margin:6px 0 3px;color:#125b59;font-weight:750}
      #market-match small{display:block;font-size:.79rem;color:#425972}
      #market-match summary,#market-match a{cursor:pointer;color:#174e89;font-weight:700}
      #market-match details{margin-top:8px;border-top:1px solid #d7e1ea;padding-top:8px}
      #market-match .test{margin:8px 0}
      #market-match .delay{color:#884700}
    </style>
    <div class="match-head"><h2 id="match-title">Market Match</h2>
    <select aria-label="Explore market conditions"><option value="">Latest readings</option>${conditions.map(c=>'<option>'+c+'</option>').join("")}</select></div>
    <div class="match-grid" aria-live="polite"></div>
    <small class="match-note"></small>
    <small>Bear Lab · <a href="bear-lab.html">See paper accounts and rules →</a></small>`;
    const select = box.querySelector("select");
    function card(symbol) {
      const book = data?.[symbol];
      const quote = readings?.[symbol];
      const m = quote?.asof && (!book?.asof || quote.asof >= book.asof) ? quote : book;
      const title = symbol === "SPY" ? "US stocks · SPY" : "Bitcoin · BTC";
      const state = select.value || m?.condition;
      const match = conditions.includes(state) && book?.selection?.[state];
      const stamp = Date.parse(m?.asof+"T00:00:00Z");
      const age = Math.floor(Date.now()/86400000)-stamp/86400000;
      const valid = Number.isFinite(age) && age>=0 && [m?.close,m?.sma20,m?.sma200].every(v=>Number.isFinite(v)&&v>0);
      const tests = ["Chameleon","Bull Trap"].map(name=>[name,match?.tests?.[name]]);
      if (!select.value && valid && !match && conditions.includes(state)) {
        return `<div class="match-card"><b>${title}</b> · ${date(m.asof)}<div class="match-result">${state}</div><small>Historical comparison unavailable</small></div>`;
      }
      if ((!select.value && !valid) || !match || !["Cash","Chameleon","Bull Trap"].includes(match.winner) ||
          tests.some(([,t])=>!t || !Number.isInteger(t.entries) || !Number.isFinite(t.net) || !Number.isFinite(t.dd))) {
        return '<div class="match-card"><b>'+title+'</b><br>Match data unavailable</div>';
      }
      const delayed = !Number.isFinite(Date.parse(m.next_due)) || Date.now() >= Date.parse(m.next_due);
      const verified = Number.isFinite(Date.parse(m.updated)) ?
        new Date(m.updated).toLocaleString("en-US",{month:"short",day:"numeric",hour:"numeric",minute:"2-digit",timeZone:"America/New_York",timeZoneName:"short"}) : "";
      const due = !delayed ? new Date(m.next_due).toLocaleString("en-US",{
        month:"short",day:"numeric",hour:"numeric",minute:"2-digit",timeZone:"America/New_York",timeZoneName:"short"
      }) : "";
      const source = verified ? `<small>${TV.esc(m.source)} · Verified ${verified}</small>${due ? "<small>Next reading due "+due+"</small>" : ""}` : "";
      const f = book?.Selector?.Forward;
      const period = tests[0][1];
      const inactive = tests.every(([,t])=>t.entries===0);
      const chosen = match.tests[match.winner];
      const usd = n => n.toLocaleString("en-US",{style:"currency",currency:"USD"});
      const vs = avg => m.close>avg?"above":m.close<avg?"below":"at";
      const caption = select.value ? "Historical scenario" :
        (delayed?'<b class="delay">Delayed · </b>':'')+date(m.asof);
      const result = chosen ? match.winner+" · "+pct(chosen.net)+" backtest total ("+chosen.start.slice(0,4)+"–"+chosen.end.slice(0,4)+")" :
        inactive ? "Cash · No historical entries" : "Cash · No historical match";
      const live = select.value ? "" : !f || f.end !== m.asof ?
        `<small class="delay">Paper account · ${f?.end ? "Last verified "+date(f.end)+" · Account update pending" : "Awaiting verification"}</small>` :
        `<small>Paper account · ${f.halted?"Halted":TV.esc(f.exposure)} · ${pct(f.net)} vs ${pct(f.hold)} benchmark</small>`;
      const stats = tests.map(([name,t])=>{
        const reason = !t.entries ? "No entries" : t.halted ? "10% halt triggered" :
          book[name]?.Early?.halted ? "10% halt in the broader test" : t.entries<10 ? "Fewer than 10 entries" :
          t.net<=0 ? "No positive return" : name===match.winner ? "Qualified" : "Lower return";
        return `<div class="test"><b>${name}</b> · ${reason}<small>${t.entries} entries · ${pct(t.net)} total · ${pct(t.dd)} max drawdown</small></div>`;
      }).join("");
      return `<div class="match-card"><div class="match-head"><b>${title}</b><small>${caption}</small></div>
        <div class="match-result">${state} · ${result}</div>
        ${select.value?"":`<small>Close ${usd(m.close)} · ${vs(m.sma20)} the 20-day average (${usd(m.sma20)}), ${vs(m.sma200)} the 200-day average (${usd(m.sma200)}).</small>`}
        ${live}
        ${select.value?"":source}
        <details><summary>Compare historical tests</summary>
        <small>${date(period.start)} – ${date(period.end)} · Only trades triggered in this condition count.</small>
        ${stats}
        <small>Chameleon follows trends. Bull Trap tests failed rallies. A match requires 10+ entries, positive net return and no 10% halt in either the condition test or the broader test. These periods were used to select the rules.</small></details></div>`;
    }
    function render() {
      box.querySelector(".match-grid").innerHTML = ["SPY","BTC"].map(card).join("");
      box.querySelector(".match-note").textContent = select.value ?
        "Historical scenario only. Paper positions stay unchanged." :
        "Market conditions update separately from paper accounts. Paper returns are since inception. Each benchmark started with 10% in the asset and 90% cash.";
    }
    select.onchange = render;
    render();
    byId("tv-key").before(box);
    if (location.hash==="#market-match") box.scrollIntoView();
  }

  // Only compare paired forward marks. Never substitute a historical test or fill gaps.
  function challenge(strategies) {
    const labels = {benchmark_spy:"S&P 500 (SPY)", benchmark_qqq:"Nasdaq 100 (QQQ)",
      benchmark_btc:"Bitcoin", benchmark_tbill:"Treasury bills", benchmark_drift:"50/50 BTC & ETH",
      benchmark_passive5:"Five-ETF mix"};
    const pairs = strategies.filter(s => {
      const a = s.equity_curve, b = s.forward_benchmark_curve;
      return Object.hasOwn(labels,s.benchmark_key) && !s.data_failure && s.forward_ledger_complete &&
        Array.isArray(a) && Array.isArray(b) && a.length >= 2 && a.length === b.length &&
        a.every((p,i) => p && b[i] && /^\d{4}-\d{2}-\d{2}$/.test(p.date) &&
          p.date === b[i].date && (!i || a[i-1].date < p.date) &&
          [p.equity,b[i].equity].every(v => Number.isFinite(v) && v > 0));
    });
    if (!pairs.length || byId("challenge")) return;
    const box = document.createElement("section");
    box.id = "challenge";
    box.setAttribute("aria-labelledby","challenge-title");
    box.innerHTML = `<style>
    #challenge{background:white;color:#152a41;border:1px solid #d7e1ea;border-radius:16px;margin:14px 0;padding:clamp(14px,2vw,26px);font:500 14px/1.45 var(--sans);box-shadow:0 5px 18px #17334c08}
    #challenge header,#challenge footer,#challenge .pick{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;position:static;background:none;padding:0;margin:0;border:0}
    #challenge h2{font:800 1.55rem/1.2 var(--sans);color:#14283e;letter-spacing:-.04em;margin:0;text-transform:none}
    #challenge small{font-size:.78rem;color:#51647a}
    #challenge select{font:650 16px var(--sans);max-width:100%;min-width:0;padding:9px;border:1px solid #c6d3df;border-radius:9px;background:#f7f9fc;color:#14283e}
    #challenge .pick{margin:14px 0 8px}
    #challenge .totals{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:10px;font-variant-numeric:tabular-nums}
    #challenge .totals div{border-top:3px solid currentColor;padding:7px 0}
    #challenge strong{display:block;font-size:clamp(19px,3vw,27px);letter-spacing:-.04em;line-height:1.25}
    #challenge svg{display:block;width:100%;height:auto;max-height:245px}
    #challenge footer{border-top:1px solid #dae3ea;margin-top:10px;padding-top:10px}
    #challenge a{color:#144e92;font-weight:700}
    </style><header><h2 id="challenge-title">The $10K Challenge</h2><small>Forward paper test</small></header>
    <div class="pick"><select aria-label="Paper strategy">${pairs.map((s,i)=>'<option value="'+i+'">'+TV.esc(s.display_name || s.name)+'</option>').join("")}</select>
    <select aria-label="Comparison period"></select></div><div class="report" aria-live="polite"></div>`;
    byId("home-hero").after(box);
    const [choice,period] = box.querySelectorAll("select");
    const cash = n => n.toLocaleString("en-US",{style:"currency",currency:"USD"});
    const day = d => Date.parse(d+"T00:00:00Z");
    const stamp = d => new Date(day(d)).toLocaleDateString("en-US",{month:"short",day:"numeric",year:"numeric",timeZone:"UTC"});
    function draw(reset) {
      const s = pairs[choice.value], a = s.equity_curve, b = s.forward_benchmark_curve;
      const last = a.length-1, end = day(a[last].date);
      if (reset) {
        period.innerHTML = '<option value="0">Since start</option>';
        for (const n of [30,90,365]) {
          if (end-day(a[0].date) >= n*86400000) period.add(new Option(n+" days",String(n)));
        }
        period.hidden = period.length === 1;
      }
      const span = Number(period.value);
      const start = span ? a.findIndex(p=>day(p.date)>=end-span*86400000) : 0;
      const lines = [a,b].map(curve=>curve.slice(start).map(p=>span ? 10000*p.equity/curve[start].equity : p.equity));
      const values = [10000,...lines.flat()], lo = Math.min(...values), hi = Math.max(...values);
      const y = v => 12+108*(hi-v)/(hi-lo || 1);
      const colors = ["#006e62","#3456a1"];
      const names = ["Strategy",labels[s.benchmark_key]];
      const gap = Math.round(lines[0].at(-1)*100)-Math.round(lines[1].at(-1)*100);
      const delta = gap ? cash(Math.abs(gap)/100)+(gap>0?" ahead":" behind") : "Even with benchmark";
      const link = s.id==="MSH-V1" ? "momentum-shield.html" : "bots.html?id="+encodeURIComponent(s.id);
      const totals = lines.map((v,i)=>`<div style="color:${colors[i]}">${names[i]}<strong>${cash(v.at(-1))}</strong>${TV.pct(v.at(-1)/10000-1)}</div>`).join("");
      const paths = lines.map((v,i)=>`<polyline stroke="${colors[i]}" stroke-width="2.7" vector-effect="non-scaling-stroke" fill="none" stroke-linejoin="round" stroke-dasharray="${i?'6 4':'none'}" points="${v.map((value,j)=>[2+j*396/Math.max(1,v.length-1),y(value)].join(",")).join(" ")}"/>`).reverse().join("");
      box.querySelector(".report").innerHTML = `
        <small>${stamp(a[start].date)} – ${stamp(a[last].date)} · ${last-start+1} matched closes</small>
        <div class="totals">${totals}</div>
        <svg viewBox="0 0 400 132" role="img" aria-label="Strategy in solid green versus benchmark in dashed blue. Horizontal line marks $10,000." preserveAspectRatio="none" style="height:clamp(120px,22vw,216px)">
        <path stroke="#c2cfdc" d="M0 ${y(10000)}H400"/>${paths}<path class="cursor" stroke="#8193ab" vector-effect="non-scaling-stroke"/></svg>
        <input type="range" min="0" max="${last-start}" value="${last-start}" aria-label="Explore balances by close" style="width:100%;margin:0;accent-color:#006e62">
        <small class="mark" style="display:block;font-variant-numeric:tabular-nums"></small>
        <footer><b>${delta}</b><a href="${link}">Strategy details →</a></footer>
        <small>${span?'Both reset to $10,000 at the first shown close.':'Both started with $10,000 before the first mark.'} Solid line shows the strategy. Dashed line shows the benchmark.</small>`;
      const slider = box.querySelector("input");
      function inspect() {
        const i = Number(slider.value);
        const label = stamp(a[start+i].date)+" · "+cash(lines[0][i])+" vs "+cash(lines[1][i]);
        slider.setAttribute("aria-valuetext",label);
        box.querySelector(".mark").textContent = label;
        const x = 2+i*396/Math.max(1,last-start);
        box.querySelector(".cursor").setAttribute("d","M"+x+" 0V132");
      }
      slider.oninput = inspect;
      inspect();
    }
    choice.onchange = () => draw(true);
    period.onchange = () => draw(false);
    draw(true);
  }

  function init() {
    if (!window.TV) return;
    var v = q();
    Promise.all(["bear-lab.json","data/market-match.json"].map(url =>
      fetch(url, {cache:"no-store"}).then(r => r.ok ? r.json() : null).catch(() => null)
    )).then(([book, readings]) => paintMarkets(book, readings));
    getJson("data/home_experiments.json" + v).then(function (summary) {
      if (summary && summary.schema === 1 && Array.isArray(summary.strategies)) {
        paintRows(summary);
        challenge(summary.strategies);
      }
    });
    getJson("data/btc_conditions.json").then(paintConditions);
    addScript("data/desk_view.js" + v).then(function () { paintDeskView(window.DESK_VIEW); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
