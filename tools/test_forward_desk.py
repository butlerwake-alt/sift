"""Forward-first homepage: exact summary parity, risk labels, links and loading."""
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def node(code):
    result = subprocess.run(['node', '-e', code], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def test_summary_preserves_every_forward_model_field():
    node(r'''
const fs=require('fs'), vm=require('vm'), assert=require('assert');
const c=vm.createContext({});c.window=c;
for(const f of ['data.js','factsheet.js','new_experiments_data.js','lab.js'])vm.runInContext(fs.readFileSync(f,'utf8'),c);
const sift=vm.runInContext('SIFT',c), summary=JSON.parse(fs.readFileSync('data/home_experiments.json','utf8'));
assert.equal(summary.schema,1);
assert.equal(summary.generated_at,c.NEW_EXPERIMENTS.generated_at);
assert.deepStrictEqual(JSON.parse(JSON.stringify(c.SiftLab.build({sift,neo:c.NEW_EXPERIMENTS}))),
  JSON.parse(JSON.stringify(c.SiftLab.build({sift,neo:summary}))));
assert(fs.statSync('data/home_experiments.json').size < fs.statSync('new_experiments_data.js').size / 10);
for(const s of summary.strategies)if(s.backtest){assert(!s.backtest.equity_curve);assert(!s.backtest.benchmark_curve);}
''')


def test_rebuild_is_idempotent_and_leaves_financial_inputs_unchanged():
    sources = ['data.js', 'history.json', 'new_experiments_data.js', 'data/trade_stories.json']
    outputs = ['index.html', 'data/home_experiments.json']
    digest = lambda name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
    before = {name: digest(name) for name in sources + outputs}
    subprocess.run(['node','tools/build_home_desk.js'],cwd=ROOT,check=True)
    assert before == {name: digest(name) for name in sources + outputs}


def test_generated_risk_and_disclosure_labels():
    html = (ROOT/'index.html').read_text(encoding='utf-8')
    assert 'Forward limit breached · still tracking' in html
    assert 'not a guaranteed stop-loss' in html
    assert 'Share-price change since disclosure' in html
    # Since the streamlined homepage (#30) the strategy cards with per-card backtest links are gone; forward rows link to
    # each strategy's forward view and the Backtests section stays one tap away in the shared tabs.
    assert html.count('view=forward') >= 2
    assert 'label: "Backtests"' in (ROOT/'site-chrome.js').read_text(encoding='utf-8')
    assert html.index('id="paper-bots"') < html.index('id="home-changes-title"')
    assert 'candidate is not a tested strategy' in html


def test_strategy_cards_have_rules_signed_returns_and_backtest_links():
    node(r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const c=vm.createContext({document:{getElementById(){return null}},location:{hash:''},addEventListener(){}});c.window=c;
for(const f of ['data.js','factsheet.js','new_experiments_data.js','lab.js','lab-ui.js'])vm.runInContext(fs.readFileSync(f,'utf8'),c);
const list=c.SiftLab.build({sift:vm.runInContext('SIFT',c),neo:c.NEW_EXPERIMENTS});
for(const s of list){
 const html=c.SiftLabUI.dashboardCard(s);
 assert(html.includes('result-rule'));assert(html.includes('result-primary'));
 assert(html.includes('view=backtest'));assert(html.includes('Historical backtest'));
 assert(html.includes('view=forward'));
}
const base=list.find(s=>s.source==='new');
for(const [ret,cls,sign] of [[.05,'is-up','+5.00%'],[-.05,'is-down','−5.00%'],[0,'is-zero','0.00%'],[null,'is-na','Not reported']]){
 const h=c.SiftLabUI.dashboardCard({...base,ret,stale:false});assert(h.includes(cls));assert(h.includes(sign));
}
const planned=c.SiftLabUI.dashboardCard({...base,ret:null,notStarted:true});
assert(planned.includes('Not started'));
''')


def test_home_loader_defers_summary_and_handles_missing_data():
    node(r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert');
async function check(fail){
 const watchers=[],requests=[],renders=[],stamp={textContent:''};
 const hosts={'more-desk':{contains(){return false}},'paper-bots':{},'markets':{},'paper-bots-stamp':stamp};
 const c={Promise,location:{hash:''},addEventListener(){},SIFT:{},
 document:{readyState:'complete',getElementById(id){return hosts[id]},querySelector(){return{src:'home.js?v=test'}},head:{appendChild(){}},createElement(){return{}}},
 SiftLab:{build(){return['desk-fallback']}},SiftLabUI:{mountHome(root,list){renders.push(list)}},prettyEtStamp:x=>x,
 IntersectionObserver:function(fn){watchers.push(fn);this.observe=()=>{};this.disconnect=()=>{}},
 fetch(url){requests.push(url);return fail?Promise.reject(new Error('offline')):Promise.resolve({ok:true,json:()=>Promise.resolve({schema:1,strategies:[],generated_at:'test'})})}};
 c.window=c;vm.createContext(c);vm.runInContext(fs.readFileSync('home.js','utf8'),c);
 assert.equal(requests.length,0);assert.equal(renders.length,1);
 watchers[0]([{isIntersecting:true}]);await new Promise(resolve=>setImmediate(resolve));
 assert.deepStrictEqual(requests,['data/home_experiments.json?v=test']);
 assert(!requests.some(x=>x.includes('new_experiments_data.js')));
 assert.equal(c.__siftNeoPending,false);
 assert(fail?stamp.textContent.includes('unavailable'):stamp.textContent.includes('updated'));
}
(async()=>{await check(false);await check(true)})().catch(e=>{console.error(e);process.exit(1)});
''')


def test_candidate_template_never_claims_results_or_approval():
    item = json.loads((ROOT/'docs/strategy-candidate.template.json').read_text())
    assert item['status'] == 'research_candidate'
    assert item['registration']['owner_reviewed'] is False
    assert item['backtest']['metrics'] is None
    assert item['forward_test']['metrics'] is None
    assert item['forward_test']['start_date'] is None
