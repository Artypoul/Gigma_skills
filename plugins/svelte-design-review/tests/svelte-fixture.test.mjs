import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { mkdtemp,readFile,rm,realpath } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { resolve,join,extname,sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { run,exitCodeFor,loadChromium } from '../skills/svelte-design-review/scripts/probe.mjs';

const version=process.env.SDR_SVELTE_MAJOR;
test('real SvelteKit SSR, delayed hydration, responsive matrix and focus regression',async()=>{
  assert.ok(['4','5'].includes(version),'Explicit fixture version required; no silent skip');
  const build=await realpath(fileURLToPath(new URL('./fixtures/svelte'+version+'/build/',import.meta.url)));
  const out=await mkdtemp(join(tmpdir(),'sdr-svelte-'));
  const server=createServer(async(req,res)=>{
    try{
      const path=new URL(req.url,'http://fixture.invalid').pathname;
      if(req.method!=='GET'||path!=='/'&&!path.startsWith('/_app/')){res.writeHead(403);res.end();return}
      const candidate=await realpath(resolve(build,'.'+(path==='/'?'/index.html':path)));
      if(!candidate.startsWith(build+sep)){res.writeHead(403);res.end();return}
      const contentType={'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json'}[extname(candidate)]??'application/octet-stream';
      res.writeHead(200,{'content-type':contentType});res.end(await readFile(candidate));
    }catch{res.writeHead(404);res.end()}
  });
  await new Promise((ok,fail)=>{server.once('error',fail);server.listen(0,'127.0.0.1',ok)});
  let browser;
  try{
    const url='http://127.0.0.1:'+server.address().port+'/';
    const raw=await (await fetch(url)).text();
    assert.match(raw,/Responsive review fixture/);
    assert.doesNotMatch(raw,/data-review-ready="yes"/,'SSR cannot assert hydrated readiness');
    const sha=process.env.CANDIDATE_SHA;
    assert.match(sha??'',/^[a-f0-9]{40}$/);
    const report=await run('responsive',['--url',url,'--fixture-id','svelte'+version,'--revision',sha,'--selector','main','--ready-selector','[data-review-ready="yes"]','--allow-paths','/_app/','--widths','320,767,768,1280','--out',out,'--screenshots','--phase','before','--run-id','baseline']);
    assert.equal(exitCodeFor(report),0,JSON.stringify(report.results.map(x=>({status:x.status,limitations:x.limitations,blocked:x.blockedRequests,failed:x.failedRequests,error:x.errorType}))));
    for(const result of report.results){assert.equal(result.appReady,true);assert.equal(result.rootHorizontalOverflow,0);assert.equal(result.artifacts.length,2)}
    // Explicitly authorized interaction check in disposable fixture, separate from geometry.
    browser=await loadChromium().launch({headless:true});
    const context=await browser.newContext({viewport:{width:320,height:900},serviceWorkers:'block'});
    try{
      await context.routeWebSocket('**/*',ws=>ws.close());
      await context.route('**/*',async route=>{
        const u=new URL(route.request().url());
        if(u.origin!==new URL(url).origin||route.request().method()!=='GET'||u.pathname!=='/'&&!u.pathname.startsWith('/_app/'))await route.abort();
        else await route.continue();
      });
      const page=await context.newPage();await page.goto(url);
      await page.locator('[data-review-ready="yes"]').waitFor();
      await page.getByRole('button',{name:'Open details'}).click();
      const close=page.getByRole('button',{name:'Close details'});
      await close.waitFor();assert.equal(await close.evaluate(el=>document.activeElement===el),true);
      await close.press('Enter');
      await page.getByRole('dialog').waitFor({state:'detached'});
      assert.equal(await page.getByRole('button',{name:'Open details'}).evaluate(el=>document.activeElement===el),true);
    }finally{await context.close()}
  }finally{if(browser)await browser.close();await new Promise(ok=>server.close(ok));await rm(out,{recursive:true,force:true})}
});
