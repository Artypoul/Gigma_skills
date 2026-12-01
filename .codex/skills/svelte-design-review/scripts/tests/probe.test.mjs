import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { mkdtemp,readFile,rm,symlink,mkdir,writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { parseArgs,loadChromium,inspectWidth,allowedFixtureRequest,run,exitCodeFor,verifyManifestArtifacts } from '../probe.mjs';
const local=['--url','http://localhost:5173','--fixture-id','test'];
const revision='a'.repeat(40);
const browserTest={skip:process.env.RUN_BROWSER_TESTS!=='1'};
test('fixture defaults, custom breakpoints and token scale',()=>{
  assert.deepEqual(parseArgs(local,'layout').widths,[390,1280]);
  const o=parseArgs([...local,'--widths','767,768,769,769','--tokens','0,4,8','--epsilon','0.5'],'responsive');
  assert.deepEqual(o.widths,[767,768,769]);assert.deepEqual(o.tokens,[0,4,8]);assert.equal(o.epsilon,0.5);
});
test('refuse unsafe or incomplete options',()=>{
  for(const args of [[],['--url','http://localhost'],['--url','https://example.com','--fixture-id','test'],['--url','http://user:pass@localhost','--fixture-id','test'],['--url','http://localhost?q=secret','--fixture-id','test'],[...local,'--widths','320,'],[...local,'--widths','0'],[...local,'--tokens','-1'],[...local,'--limit','0'],[...local,'--screenshots'],[...local,'--bogus'],[...local,'--run-id','../escape'],[...local,'--out','tmp'],[...local,'--allow-paths','/']])assert.throws(()=>parseArgs(args,'layout'));
});
test('request allowlist denies egress, writes, frames and redirects to other paths',()=>{
  const o=parseArgs([...local,'--allow-paths','/assets/'],'layout');
  assert.equal(allowedFixtureRequest(o,'http://localhost:5173/','GET',true,true),true);
  assert.equal(allowedFixtureRequest(o,'http://localhost:5173/assets/app.js','GET',true,false),true);
  for(const [url,method,frame,nav] of [['http://localhost:5173/write','GET',true,false],['http://localhost:5173/','POST',true,false],['http://localhost:5173/assets/a','GET',false,false],['https://example.com/a','GET',true,false],['http://localhost:5173/assets/a','GET',true,true],['http://localhost:5173/assets/%2fwrite','GET',true,false]])assert.equal(allowedFixtureRequest(o,url,method,frame,nav),false);
});
test('exit statuses separate complete diagnostics from incomplete and errors',()=>{
  const a={sha256:'b'.repeat(64),bytes:10};
  const full={caseId:'x',status:'measured',appReady:true,stable:true,fontsReady:true,imagesReady:true,beforeHash:'same',afterHash:'same',artifacts:[{kind:'geometry',...a},{kind:'screenshot',...a}]};
  const base={schemaVersion:2,matrix:[{caseId:'x'}],status:'measured',results:[full]};
  assert.equal(exitCodeFor(base),0);
  assert.equal(exitCodeFor({...base,results:[]}),2);
  assert.equal(exitCodeFor({...base,results:[{...full,status:'incomplete'}]}),2);
  assert.equal(exitCodeFor({...base,results:[{...full,status:'error'}]}),1);
  assert.equal(exitCodeFor({...base,matrix:[],results:[]}),1);
});
async function fixture(handler,fn){
  const server=createServer(handler);await new Promise((ok,fail)=>{server.once('error',fail);server.listen(0,'127.0.0.1',ok)});
  try{await fn('http://127.0.0.1:'+server.address().port)}finally{await new Promise(ok=>server.close(ok))}
}
const html=(res,body)=>{res.setHeader('content-type','text/html');res.end(body)};
const layout='<!doctype html><link rel="icon" href="data:,"><meta name="viewport" content="width=device-width"><style>body{margin:0}main{width:500px;padding:13px}.scroll{width:120px;overflow-x:auto}.child{width:220px}.stack{position:relative;height:100px}.stack span{position:absolute;width:60px;height:60px;left:0;top:0}</style><main><div class="scroll"><div class="child">long</div></div><div class="stack"><span>A</span><span>B</span></div></main>';
test('Chromium: overflow, overlap, spacing and deny POST, GET side effects, iframe, redirect and WS',browserTest,async()=>{
  let writes=0,egress=0;
  await fixture((req,res)=>{if(req.url!=='/'){egress++;res.end('unexpected');return}
    html(res,layout+'<script>fetch("/write",{method:"POST"}).catch(()=>{});fetch("/mutate").catch(()=>{});new WebSocket("ws://"+location.host+"/ws");document.querySelector("main").setAttribute("data-ready","1")</script><iframe src="/frame"></iframe>');},async url=>{
    let browser;
    try{browser=await loadChromium().launch({headless:true});
      const o=parseArgs(['--url',url,'--fixture-id','test','--selector','main','--tokens','0,4,8,12,16','--epsilon','0.5','--ready-selector','[data-ready]'],'layout');
      const result=await inspectWidth(browser,o,320);
      assert.ok(result.rootHorizontalOverflow>0);assert.ok(result.candidateCounts.siblingOverlap>0);
      assert.ok(result.candidates.spacingOutlier.some(x=>x.property==='paddingTop'&&x.value===13));
      assert.ok(result.candidates.viewportSpill.some(x=>x.scrollOrClipAncestor)||result.candidates.clipping.some(x=>x.overflow==='auto'));
      assert.equal(writes,0);assert.equal(egress,0);assert.ok(result.blockedRequests>=3);assert.equal(result.status,'incomplete');
    }finally{if(browser)await browser.close()}
  });
});
test('Chromium: readiness, immutable evidence, before/after and missing hydration',browserTest,async()=>{
  const out=await mkdtemp(join(tmpdir(),'sdr-'));
  try{
    await fixture((req,res)=>html(res,layout+'<script>setTimeout(()=>document.querySelector("main").setAttribute("data-ready","1"),250)</script>'),async url=>{
      const args=['--url',url,'--fixture-id','test','--selector','main','--widths','320','--out',out,'--revision',revision,'--screenshots','--ready-selector','[data-ready]'];
      const before=await run('layout',[...args,'--phase','before','--run-id','baseline']);
      assert.equal(exitCodeFor(before),0);assert.equal(before.results[0].appReady,true);
      assert.equal(before.results[0].artifacts.length,2);
      const manifest=await readFile(join(out,'baseline','manifest.json'));
      await assert.rejects(run('layout',[...args,'--phase','before','--run-id','baseline']));
      assert.deepEqual(await readFile(join(out,'baseline','manifest.json')),manifest);
      const after=await run('layout',[...args,'--phase','after','--baseline-run','baseline','--run-id','after']);
      assert.equal(after.comparison,'comparable');assert.equal(exitCodeFor(after),0);
      const incomplete=await run('layout',[...args.filter((_,i)=>i<args.length-2),'--run-id','missing-ready']);
      assert.equal(exitCodeFor(incomplete),2);assert.ok(incomplete.results[0].limitations.includes('app-ready-not-proven'));
    });
  }finally{await rm(out,{recursive:true,force:true})}
});
test('Chromium: redirect to unapproved destination never reaches server',browserTest,async()=>{
  let destination=0;
  await fixture((req,res)=>{if(req.url==='/'){res.writeHead(302,{location:'/mutate'});res.end()}else{destination++;res.end('unexpected')}},async url=>{
    const browser=await loadChromium().launch({headless:true});
    try{await assert.rejects(inspectWidth(browser,parseArgs(['--url',url,'--fixture-id','test'],'layout'),320));assert.equal(destination,0)}
    finally{await browser.close()}
  });
});
test('Chromium: unstable geometry remains incomplete',browserTest,async()=>{
  const out=await mkdtemp(join(tmpdir(),'sdr-drift-'));
  try{await fixture((req,res)=>html(res,layout+'<script>document.querySelector("main").setAttribute("data-ready","1");let n=0;setInterval(()=>document.querySelector("main").style.width=(500+(++n)%200)+"px",15)</script>'),async url=>{
    const report=await run('layout',['--url',url,'--fixture-id','test','--widths','320','--selector','main','--ready-selector','[data-ready]','--out',out,'--revision',revision,'--screenshots']);
    assert.equal(exitCodeFor(report),2);assert.ok(report.results[0].limitations.includes('capture-drift'));
  })}finally{await rm(out,{recursive:true,force:true})}
});

test('manifest validation rejects traversal, duplicate artifacts and tampered bytes',async()=>{
  const root=await mkdtemp(join(tmpdir(),'sdr-verify-'));
  try{
    await mkdir(join(root,'before','w320-h900'),{recursive:true});
    const artifacts=[];
    for(const [kind,name] of [['geometry','geometry.json'],['screenshot','screenshot.png']]){
      const path='before/w320-h900/'+name,bytes=Buffer.from(kind);
      await writeFile(join(root,path),bytes);
      artifacts.push({kind,path,bytes:bytes.length,sha256:createHash('sha256').update(bytes).digest('hex')});
    }
    const base={schemaVersion:2,runId:'baseline',revision,phase:'before',matrixSignature:'b'.repeat(64),matrix:[{caseId:'w320-h900'}],status:'measured',results:[{caseId:'w320-h900',status:'measured',appReady:true,stable:true,fontsReady:true,imagesReady:true,beforeHash:'same',afterHash:'same',artifacts}]};
    assert.equal(await verifyManifestArtifacts(base,root),true);
    for(const value of ['../before','before/../before','/before'])await assert.rejects(verifyManifestArtifacts({...base,phase:value},root),/identity/);
    const traversal=structuredClone(base);traversal.matrix[0].caseId=traversal.results[0].caseId='../w320-h900';
    await assert.rejects(verifyManifestArtifacts(traversal,root),/case ID/);
    const duplicate=structuredClone(base);duplicate.results[0].artifacts.push(artifacts[0]);
    await assert.rejects(verifyManifestArtifacts(duplicate,root),/Duplicate/);
    await writeFile(join(root,artifacts[0].path),'changed');
    await assert.rejects(verifyManifestArtifacts(base,root),/hash mismatch/);
  }finally{await rm(root,{recursive:true,force:true})}
});
