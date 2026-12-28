/* Real Chromium checks against the GitHub Pages /sift/ path. No external feeds. */
const {chromium} = require(process.env.SIFT_PLAYWRIGHT_MODULE || "playwright");
const http = require("node:http"), fs = require("node:fs"), path = require("node:path"), assert = require("node:assert/strict");
const root = path.resolve(__dirname, "..");
const output = process.env.SIFT_REVIEW_DIR || path.resolve(root, "..", "sift-website-review");
const mime = {".html":"text/html", ".css":"text/css", ".js":"text/javascript", ".mjs":"text/javascript", ".json":"application/json", ".svg":"image/svg+xml", ".png":"image/png", ".ico":"image/x-icon"};
const server = http.createServer((req,res) => {
  const url = new URL(req.url, "http://localhost");
  const rel = decodeURIComponent(url.pathname).replace(/^\/sift\//, "");
  const file = path.resolve(root, rel || "index.html");
  if (!file.startsWith(root+path.sep) || rel.split(/[\\/]/).includes(".git")) {res.writeHead(403);return res.end();}
  let target = file;
  if (fs.existsSync(target) && fs.statSync(target).isDirectory()) target=path.join(target,"index.html");
  if (!fs.existsSync(target)) {res.writeHead(404);return res.end();}
  res.setHeader("Content-Type",(mime[path.extname(target)]||"application/octet-stream")+"; charset=utf-8");
  fs.createReadStream(target).pipe(res);
});
(async()=>{
  fs.mkdirSync(output,{recursive:true});
  await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
  const origin="http://127.0.0.1:"+server.address().port;
  const browser=await chromium.launch({headless:true, ...(process.env.SIFT_CHROME_PATH?{executablePath:process.env.SIFT_CHROME_PATH}:{})});
  const results=[];
  try {
    for(const [device,width,height] of [["desktop",1440,1000],["mobile",390,844]]) {
      const ctx=await browser.newContext({viewport:{width,height},timezoneId:"America/New_York"});
      await ctx.route("**/*",route=>route.request().url().startsWith(origin)?route.continue():route.abort());
      const page=await ctx.newPage(), errors=[],requests=[];
      page.on("pageerror",e=>errors.push(e.message));
      page.on("request",r=>requests.push(r.url()));
      await page.goto(origin+"/sift/",{waitUntil:"networkidle"});
      assert.equal(await page.locator(".home-forward-results li a").count(),4);
      assert(!(await page.locator("#paper-bots").isVisible()), "Dashboard tools should start collapsed");
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"Horizontal overflow on compact homepage");
      await page.screenshot({path:path.join(output,"homepage-"+device+".png")});
      await page.locator("#more-strategies > summary").click();
      await page.locator("#paper-bots").scrollIntoViewIfNeeded();
      await page.waitForFunction(()=>document.querySelector("#paper-bots-stamp").textContent.startsWith("Tracker updated"));
      assert.equal(await page.locator(".result-card").count(),6);
      assert(!requests.some(u=>u.includes("/new_experiments_data.js")),"Full experiment bundle loaded on homepage");
      assert(requests.some(u=>u.includes("/data/home_experiments.json")),"No summary request");
      assert.equal(await page.locator(".result-card .strategy-actions a:text-is('Historical backtest')").count(),6);
      await page.getByRole("tab",{name:"Recent Trades",exact:true}).click();
      assert(await page.locator("#lab-panel-activity").isVisible());
      await page.getByRole("tab",{name:"Forward Tests",exact:true}).click();
      await page.getByRole("button",{name:"Crypto",exact:true}).first().click();
      assert((await page.locator(".result-card").count())>0);
      await page.getByRole("button",{name:"All",exact:true}).first().click();
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"Horizontal overflow");
      await page.locator("#paper-bots").screenshot({path:path.join(output,"forward-cards-"+device+".png")});
      await page.screenshot({path:path.join(output,"forward-desk-"+device+".png"),fullPage:true});
      await page.evaluate(()=>document.documentElement.setAttribute("data-theme","light"));
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
      await page.locator("#paper-bots").screenshot({path:path.join(output,"forward-cards-"+device+"-light.png")});
      if(device==="desktop") {
        const first=page.locator(".result-card .strategy-actions a[href*='view=forward']").first();
        await first.click(); await page.waitForLoadState('networkidle');
        assert(new URL(page.url()).searchParams.get("view")==="forward");
        await page.locator('#fs-panel-forward').waitFor({state:'visible'});
        await page.goto(origin+"/sift/#leaderboard");
        await page.locator("#paper-bots").scrollIntoViewIfNeeded();
        await page.waitForFunction(()=>window.NEW_EXPERIMENTS);
        await page.locator('.result-card .strategy-actions a[href*="bots.html"][href*="view=backtest"]').first().click();
        await page.waitForLoadState('networkidle');
        assert(new URL(page.url()).searchParams.get("view")==="backtest");
        await page.locator('#fs-panel-backtest').waitFor({state:'visible'});
        assert.equal(await page.locator('#fs-tab-backtest').getAttribute('aria-selected'),'true');
      }
      assert.deepEqual(errors,[],"JavaScript errors");
      results.push({device,width,height,cards:6,summaryOnly:true,backtestLinks:true,jsErrors:errors});
      await ctx.close();
    }
    fs.writeFileSync(path.join(output,"browser-verification.json"),JSON.stringify({status:"PASS",results},null,2));
    console.log(JSON.stringify({status:"PASS",results,output}));
  } finally {await browser.close();server.close();}
})().catch(e=>{console.error(e);server.close();process.exitCode=1;});
