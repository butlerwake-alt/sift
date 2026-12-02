#!/usr/bin/env node
/* Optional browser smoke test for the homepage, Follow the Money outcomes, Bot Trade Replay and
   Experiment Journal at phone and desktop widths. Not part of the site build.

   Setup (outside the repo):   npm i playwright-core     and have Google Chrome installed
   Run:   python3 -m http.server 8123 &   node tools/e2e_smoke.js [baseUrl] [screenshotDir]
*/
const path = require('path');
let chromium;
try { ({ chromium } = require('playwright-core')); } catch (e) {
  console.error('playwright-core is not installed (npm i playwright-core).'); process.exit(2);
}

const BASE = process.argv[2] || 'http://127.0.0.1:8123';
const OUT = process.argv[3] || '/tmp/sift-e2e';
const CHROME = process.env.CHROME_PATH || '/usr/local/bin/google-chrome';
require('fs').mkdirSync(OUT, { recursive: true });

const results = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail });
  console.log((ok ? 'PASS ' : 'FAIL ') + name + (detail && !ok ? ' :: ' + detail : ''));
}

async function open(browser, w, h, url) {
  const page = await browser.newPage({ viewport: { width: w, height: h } });
  const errs = [];
  page.on('pageerror', (e) => errs.push('pageerror: ' + e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/ERR_|fonts|net::/.test(m.text())) errs.push(m.text()); });
  await page.goto(BASE + url, { waitUntil: 'load' });
  await page.waitForTimeout(1500);
  page.__errs = errs;
  return page;
}

async function noOverflow(page, label) {
  const w = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  check(label + ': no horizontal overflow', w[0] <= w[1] + 1, w.join(' > '));
}

(async () => {
  const browser = await chromium.launch({ executablePath: CHROME, args: ['--no-sandbox'] });
  for (const [label, w, h] of [['phone', 390, 844], ['desktop', 1280, 900]]) {
    // ---- homepage
    let p = await open(browser, w, h, '/index.html');
    const hero = await p.evaluate(() => {
      const h1 = document.querySelector('#home-hero h1').getBoundingClientRect();
      const btns = Array.from(document.querySelectorAll('#home-hero .hero-cta-main a')).map((a) => [a.textContent.trim(), a.getBoundingClientRect().top, a.getBoundingClientRect().height]);
      return { h1: h1.bottom, btns, stamps: document.querySelectorAll('#home-hero .updated-stamp').length, facts: !!document.getElementById('hero-facts') };
    });
    check(label + ' home: two hero buttons directly below the headline', hero.btns.length === 2 && hero.btns[0][0] === 'Watch the Paper Bots' && hero.btns[1][0] === 'Follow the Money' && hero.btns[0][1] >= hero.h1 - 2 && hero.btns[0][1] - hero.h1 < 60, JSON.stringify(hero));
    check(label + ' home: buttons are tap-sized', hero.btns.every((b) => b[2] >= 44));
    check(label + ' home: one compact update line, no stat cards', hero.stamps === 1 && !hero.facts);
    const wc = await p.evaluate(() => ({ n: document.querySelectorAll('#what-changed .wc-card').length, hrefs: Array.from(document.querySelectorAll('#what-changed .wc-card h3 a')).map((a) => a.getAttribute('href')), top: document.getElementById('what-changed').getBoundingClientRect().top, heroBottom: document.getElementById('home-hero').getBoundingClientRect().bottom }));
    check(label + ' home: What changed today? shows 1-3 real items just under the hero', wc.n >= 1 && wc.n <= 3 && Math.abs(wc.top - wc.heroBottom) < 80, JSON.stringify(wc));
    const order = await p.evaluate(() => ['home-hero', 'what-changed', 'paper-bots', 'leaderboard', 'research-trail', 'markets', 'board'].map((id) => document.getElementById(id).getBoundingClientRect().top + scrollY));
    check(label + ' home: Market Watch and strategy list are below the leaderboard', order.every((v, i) => i === 0 || v > order[i - 1]), order.join(','));
    const nav = await p.evaluate(() => {
      const panel = document.getElementById('site-menu');
      const links = Array.from(panel.querySelectorAll(':scope > a')).map((a) => [a.textContent.trim(), a.className]);
      return links;
    });
    check(label + ' nav: Follow the Money is the primary CTA, Meme Coins is a plain link',
      nav.some((l) => l[0] === 'Follow the Money' && /nav-cta/.test(l[1])) && nav.some((l) => l[0] === 'Meme Coins' && !/nav-cta/.test(l[1])), JSON.stringify(nav));
    const risk = await p.evaluate(() => document.getElementById('home-risk-mount').innerText);
    check(label + ' home: risk snapshot names both groups', /Desk strategies/i.test(risk) && /Paper bots/i.test(risk) && /Forward breach · still tracking/i.test(risk) && /Nasdaq Social Five/i.test(risk) && !/\d\s*\n?\s*Halted/i.test(risk), risk.slice(0, 200));
    const lb = await p.evaluate(() => document.getElementById('leaderboard-mount').innerText);
    if (w >= 1000) check(label + ' home: leaderboard flags Nasdaq Social Five forward breach', /−12\.40%/.test(lb) && /Forward breach · still tracking/i.test(lb));
    await noOverflow(p, label + ' home');
    await p.screenshot({ path: path.join(OUT, label + '-home.png') });
    check(label + ' home: no console errors', p.__errs.length === 0, p.__errs.join(' | '));
    // What changed: every link resolves to a page that renders
    for (const href of wc.hrefs) {
      const q = await open(browser, w, h, '/' + href);
      const ok = await q.evaluate(() => document.body.innerText.length > 400 && !/not available|not in the current data/i.test(document.querySelector('main').innerText.slice(0, 600)));
      check(label + ' home: item link opens its detail (' + href + ')', ok);
      await q.close();
    }
    await p.close();

    // ---- Follow the Money
    p = await open(browser, w, h, '/follow_money.html');
    check(label + ' fm: featured section and three views', await p.locator('h2:has-text("Which disclosed trades paid off?")').count() === 1 && await p.locator('.fm-tab').count() === 3);
    const first = await p.locator('#fm-view-panel .fm-story').first().innerText();
    check(label + ' fm: card shows ticker, person, action, trade date, filing date, lag, filing link',
      /TICKER/i.test(first) && /REPORTED TRADE DATE|QUARTER-END/i.test(first) && /PUBLIC FILING DATE/i.test(first) && /DISCLOSURE LAG/i.test(first) && /Original filing/i.test(first));
    check(label + ' fm: estimates and hypotheticals are labeled', /Price-based estimate/i.test(first) && /hypothetical|Unavailable/i.test(first));
    const counts = await p.locator('.fm-counts').innerText();
    check(label + ' fm: scored and insufficient counts shown', /\d+ scored/.test(counts) && /without enough data/.test(counts), counts);
    for (const win of ['5', '60', '20']) {
      await p.locator('.fm-seg-btn', { hasText: win + ' sessions' }).first().click();
      const t = await p.locator('.fm-counts').innerText();
      check(label + ' fm: window ' + win + ' updates counts and URL', new RegExp('at ' + win + ' sessions').test(t));
    }
    await p.locator('.fm-seg-btn', { hasText: 'Congress' }).click();
    const cards = await p.locator('#fm-view-panel .fm-story .chip').allInnerTexts();
    check(label + ' fm: source filter limits cards to Congress', cards.length > 0 && !cards.some((c) => /13F FUND|INSIDER FORM 4/i.test(c)), cards.slice(0, 5).join(','));
    await p.getByRole('button', { name: 'Sells', exact: true }).click();
    const empty = await p.locator('#fm-view-panel').innerText();
    check(label + ' fm: Buys view with sells-only filter explains itself', /Buys That Rose lists buys/.test(empty));
    await p.getByRole('button', { name: 'Buys and sells', exact: true }).click();
    await p.getByRole('button', { name: 'All sources', exact: true }).click();
    await p.click('#fm-tab-sales');
    const sale = await p.locator('#fm-view-panel .fm-story').first().innerText();
    check(label + ' fm: sales card shows decline and says not realized profit', /−\d/.test(sale) && /Not realized profit/i.test(sale));
    await p.click('#fm-tab-exits');
    const exits = await p.locator('#fm-view-panel').innerText();
    check(label + ' fm: verified exits empty state', /No verified profitable exits yet/.test(exits) && /Qualifying exits/i.test(exits));
    check(label + ' fm: URL carries the view', /view=exits/.test(p.url()));
    await p.click('#fm-tab-buys');
    const rows = await p.locator('#all-disclosures tbody tr').count();
    check(label + ' fm: View all disclosures lists every outcome', rows >= 20 && await p.locator('a.fm-view-all').getAttribute('href') === '#all-disclosures');
    const losers = await p.locator('#all-disclosures td.tone-down').count();
    check(label + ' fm: full list includes losing outcomes', losers > 0);
    await noOverflow(p, label + ' fm');
    check(label + ' fm: no console errors', p.__errs.length === 0, p.__errs.join(' | '));
    await p.close();

    // ---- story deep link
    const share = JSON.parse(require('fs').readFileSync(path.join(__dirname, '..', 'data', 'share_links.json'), 'utf8'));
    p = await open(browser, w, h, '/' + share.disclosure_story.path);
    const vis = await p.evaluate(() => {
      const c = document.querySelector('.fm-story-detail');
      const svg = c && c.querySelector('.fm-chart-svg');
      const r = svg && svg.getBoundingClientRect();
      return { h2: c && c.querySelector('h2') && c.querySelector('h2').innerText, chartBottom: r && r.bottom, vh: window.innerHeight, chartTop: r && r.top, markers: c ? c.querySelectorAll('.fm-marker').length : 0, title: document.title };
    });
    check(label + ' story link: story card and chart visible without scrolling', vis.h2 && vis.chartTop > 0 && vis.chartBottom <= vis.vh, JSON.stringify(vis));
    check(label + ' story link: chart has trade, filing and modeled-entry markers', vis.markers >= 3, String(vis.markers));
    check(label + ' story link: page title is story-specific', /Follow the Money/.test(vis.title) && !/^Which disclosed/.test(vis.title), vis.title);
    await p.screenshot({ path: path.join(OUT, label + '-story.png') });
    await noOverflow(p, label + ' story');
    await p.goto(BASE + '/follow_money.html?story=does-not-exist-000000');
    await p.waitForTimeout(1000);
    check(label + ' story link: unknown id shows a clear message', /not in the current data/.test(await p.locator('.fm-detail').innerText()));
    await p.close();

    // ---- Replay
    p = await open(browser, w, h, '/replay.html?bot=B-NEW-4');
    const rv = await p.evaluate(() => {
      const svg = document.querySelector('.rp-svg').getBoundingClientRect();
      return { bottom: svg.bottom, vh: window.innerHeight, top: svg.top, tabs: Array.from(document.querySelectorAll('.rp-tabs .fm-tab')).map((t) => t.textContent) };
    });
    check(label + ' replay: chart visible immediately; separate tabs', rv.top > 0 && rv.bottom <= rv.vh && rv.tabs.join('|') === 'Forward Paper Test|Historical Backtest', JSON.stringify(rv));
    const fwd = await p.locator('#rp-panel').innerText();
    check(label + ' replay: forward tab shows days tracked, return vs benchmark, drawdown, trigger', /Days tracked/i.test(fwd) && /Return/i.test(fwd) && /Max drawdown/i.test(fwd) && /Recorded trigger or rule/i.test(fwd) && /Simulated fill/i.test(fwd));
    check(label + ' replay: gaps are stated', /not measured|not recorded/i.test(fwd));
    check(label + ' replay: Why we picked this', /Why we picked this/.test(await p.locator('main').innerText()));
    await p.click('#rp-tab-backtest');
    check(label + ' replay: backtest tab labeled not forward results', /not forward results/i.test(await p.locator('.rp-banner').innerText()));
    const markers = await p.locator('.rp-marker').count();
    check(label + ' replay: backtest has tappable markers for every fill event', markers === 22, String(markers));
    const before = await p.locator('#rp-event h3').innerText();
    await p.locator('.rp-marker').nth(5).dispatchEvent('click');
    const after = await p.locator('#rp-event h3').innerText();
    check(label + ' replay: tapping a marker selects that fill', before !== after && /Band rebalance/.test(after), before + ' -> ' + after);
    const ev = await p.locator('#rp-event').innerText();
    check(label + ' replay: event shows trigger weight, timestamp note, fills, benchmark', /BTC weight was \d+\.\d%/.test(ev) && /time of day/i.test(ev) && /SELL/.test(ev) && /BUY/.test(ev) && /Benchmark over the same dates/i.test(ev));
    await p.locator('.rp-controls button', { hasText: 'Next fill' }).click();
    check(label + ' replay: next fill moves selection', (await p.locator('#rp-event h3').innerText()) !== after);
    await p.locator('.rp-controls button', { hasText: 'Linear' }).click();
    check(label + ' replay: scale toggle', /Linear scale/.test(await p.locator('.rp-scale-note').innerText()) && /scale=linear/.test(p.url()));
    await p.screenshot({ path: path.join(OUT, label + '-replay-backtest.png') });
    await noOverflow(p, label + ' replay');
    check(label + ' replay: no console errors', p.__errs.length === 0, p.__errs.join(' | '));
    await p.goto(BASE + '/replay.html?bot=B-NEW-4&tab=backtest&fill=b-2018-03-28');
    await p.waitForTimeout(800);
    check(label + ' replay: deep link opens tab and fill', /Mar 28, 2018/.test(await p.locator('#rp-event h3').innerText()));
    await p.goto(BASE + '/replay.html?bot=nope');
    await p.waitForTimeout(800);
    check(label + ' replay: unknown bot shows message', /not available/.test(await p.locator('#replay-root').innerText()));
    await p.close();

    // ---- Journal
    p = await open(browser, w, h, '/journal.html');
    const total = await p.locator('.jr-entry').count();
    check(label + ' journal: lists all experiments', total === 62, String(total));
    await p.goto(BASE + '/journal.html?status=halted');
    await p.waitForTimeout(800);
    check(label + ' journal: halted filter shows honest empty state', /No experiment is halted on record/.test(await p.locator('#jr-list').innerText()));
    await p.goto(BASE + '/journal.html?flag=failed');
    await p.waitForTimeout(800);
    const failed = await p.locator('.jr-entry').count();
    check(label + ' journal: failed experiments are listed', failed >= 6, String(failed));
    await p.goto(BASE + '/journal.html#desk-9');
    await p.waitForTimeout(800);
    const open9 = await p.evaluate(() => { const d = document.getElementById('desk-9'); return d && d.open; });
    check(label + ' journal: deep link opens entry', open9);
    await p.goto(BASE + '/journal.html?flag=ai');
    await p.waitForTimeout(800);
    check(label + ' journal: AI-proposed filter is honestly empty', /No record says/.test(await p.locator('#jr-list').innerText()));
    await noOverflow(p, label + ' journal');
    check(label + ' journal: no console errors', p.__errs.length === 0, p.__errs.join(' | '));
    await p.close();
  }
  await browser.close();
  const failed = results.filter((r) => !r.ok);
  console.log('\n' + (results.length - failed.length) + '/' + results.length + ' checks passed');
  process.exit(failed.length ? 1 : 0);
})();
