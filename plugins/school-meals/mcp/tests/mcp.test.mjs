import test from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { openDatabase } from '../src/db/sqlite.mjs';
import { SchoolMealsStore, provisionSchool, registerSyntheticSource } from '../src/store.mjs';
import { createDispatcher, toolsFor } from '../src/server.mjs';
import { boundedLines, serveBoundedRequests } from '../src/transport.mjs';
import { Readable } from 'node:stream';
const request=(id,method,params)=>({jsonrpc:'2.0',id,method,params});
const init=request(1,'initialize',{protocolVersion:'2025-06-18',capabilities:{},clientInfo:{name:'test',version:'1'}});
const initialized={jsonrpc:'2.0',method:'notifications/initialized'};
test('stdio MCP: initialize, list, schemas, trusted approval, scoped read, real persistence',async t=>{
  process.umask(0o077);
  const dir=mkdtempSync(join(tmpdir(),'school-mcp-')),file=join(dir,'school.sqlite'),db=openDatabase(file);
  const school='school',actor='operator';
  provisionSchool(db,{school,actors:[{actor,role:'operator'},{actor:'approver',role:'approver'}],year:'year',start:'2026-09-01',end:'2027-06-30'});
  const sourceVersionId=registerSyntheticSource(db,{school,sourceKey:'roster',version:'1',kind:'roster',actors:[actor,'approver'],payload:{year:'year',category:'benefit',mealType:'lunch',start:'2026-11-01',end:'2026-11-30',inventory:['row'],rows:[{rowKey:'row',kind:'student',name:'Synthetic One',class:'7 A',namespace:'test',externalId:'1'}]}});
  const child=spawn(process.execPath,[fileURLToPath(new URL('../src/server.mjs',import.meta.url))],{env:{...process.env,SCHOOL_MEALS_SYNTHETIC:'1',SCHOOL_MEALS_DB:file,SCHOOL_MEALS_SCHOOL:school,SCHOOL_MEALS_ACTOR:actor},stdio:['pipe','pipe','pipe']});
  let stdout='',stderr='';child.stdout.setEncoding('utf8');child.stderr.setEncoding('utf8');child.stderr.on('data',c=>stderr+=c);
  const waiting=new Map();let seq=1;
  child.stdout.on('data',chunk=>{stdout+=chunk;for(;;){const i=stdout.indexOf('\n');if(i<0)break;const x=JSON.parse(stdout.slice(0,i));stdout=stdout.slice(i+1);waiting.get(x.id)?.(x);waiting.delete(x.id);}});
  const send=msg=>new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('MCP response timeout '+stderr)),5000);
    waiting.set(msg.id,x=>{clearTimeout(timer);resolve(x);});child.stdin.write(JSON.stringify(msg)+'\n');
  });
  const call=(name,args)=>send(request(++seq,'tools/call',{name,arguments:args}));
  const value=x=>JSON.parse(x.result.content[0].text);
  try{
    assert.equal((await send(init)).result.protocolVersion,'2025-06-18');
    child.stdin.write(JSON.stringify(initialized)+'\n');
    const list=(await send(request(++seq,'tools/list',{}))).result.tools;
    assert.ok(list.some(t=>t.name==='commit_import'));assert.ok(list.some(t=>t.name==='get_class_summary'));assert.ok(!list.some(t=>t.name.includes('approve')));
    assert.equal(value(await call('list_sources',{kind:'roster'})).rows[0].sourceVersionId,sourceVersionId);
    assert.equal((await call('list_sources',{kind:'bad'})).error.code,-32602);
    assert.equal((await call('prepare_roster_import',{sourceVersionId,actor:'approver'})).error.code,-32602);
    assert.equal(value(await call('prepare_attendance_import',{sourceVersionId})).code,'SOURCE_KIND_MISMATCH');
    const staged=await call('prepare_roster_import',{sourceVersionId});
    const p=value(staged);assert.deepEqual(staged.result.structuredContent,p);
    assert.deepEqual(value(await call('get_import_issues',{importId:p.importId})).rows,[]);
    assert.ok(list.every(t=>t.outputSchema?.type==='object'));
    const approver=new SchoolMealsStore(db,{school,actor:'approver'});
    const {approvalId}=approver.approve(p.importId,p.planHash);
    const args={importId:p.importId,planHash:p.planHash,approvalId,idempotencyKey:'mcp_test'};
    const receipt=value(await call('commit_import',args));
    assert.equal(receipt.status,'approved');assert.equal(receipt.entries,undefined);
    assert.deepEqual(value(await call('commit_import',args)),receipt);
    assert.deepEqual(value(await call('verify_import',{importId:p.importId})),receipt);
    const versions=value(await call('list_rosters',{limit:1}));
    assert.equal(versions.rows[0].versionId,receipt.versionId);
    assert.deepEqual(value(await call('list_journals',{rosterId:receipt.versionId})).rows,[]);
    const page=value(await call('get_roster',{versionId:receipt.versionId,limit:1}));
    assert.equal(page.entries.length,1);assert.equal(page.entries[0].name,undefined);
    assert.equal(value(await call('get_run',{importId:p.importId})).status,'committed');
    assert.equal(value(await call('get_roster',{versionId:'foreign'})).code,'ACCESS_DENIED');
  }finally{
    child.stdin.end();await new Promise(resolve=>{if(child.exitCode!==null)resolve();else child.once('close',resolve);});
    db.close();rmSync(dir,{recursive:true,force:true});
  }
});
test('protocol state rejects premature calls and unknown tools',()=>{
  const d=createDispatcher({});
  assert.equal(d(request(1,'tools/list',{})).error.code,-32000);
  assert.equal(d(init).result.serverInfo.name,'school-meals-synthetic');
  assert.equal(d(initialized),null);
  assert.equal(d(request(2,'tools/call',{name:'approve',arguments:{}})).error.code,-32602);
});


test('MCP export annotations flag a copy write as destructive',()=>{
  const tools=toolsFor({},{}),apply=tools.find(t=>t.name==='apply_export'),prepare=tools.find(t=>t.name==='prepare_export');
  assert.equal(apply.annotations.readOnlyHint,false);assert.equal(apply.annotations.destructiveHint,true);
  assert.equal(prepare.annotations.destructiveHint,false);
});

test('protocol validates initialization, preserves legacy results and gives safe recovery advice',()=>{
  const store={prepare(){throw Error('COMMIT_READBACK_UNVERIFIED_RETRY_SAME_KEY');}};
  const d=createDispatcher(store);
  assert.equal(d(request(1,'initialize',{protocolVersion:'2025-06-18'})).error.code,-32602);
  d(init);d(initialized);
  const r=d(request(2,'tools/call',{name:'prepare_roster_import',arguments:{sourceVersionId:'s'}})).result;
  assert.equal(r.isError,true);assert.equal(r.structuredContent.nextAction,'VERIFY_IMPORT_OR_RETRY_IDENTICAL_KEY');
  assert.equal(r.structuredContent.businessEffect,'committed');
  assert.equal(d(request(3,'tools/call',{name:'list_sources',arguments:null})).error.code,-32602);
  const old=createDispatcher(store);old(request(1,'initialize',{...init.params,protocolVersion:'2024-11-05'}));old(initialized);
  assert.equal(old(request(2,'tools/list',{})).result.tools[0].outputSchema,undefined);
  assert.equal(old(request(3,'tools/call',{name:'prepare_roster_import',arguments:{sourceVersionId:'s'}})).result.structuredContent,undefined);
});
test('byte framing rejects oversized or truncated input before dispatch and preserves split UTF-8',async()=>{
  async function collect(chunks,max){const out=[];for await(const s of boundedLines(Readable.from(chunks),max))out.push(s);return out;}
  const bytes=Buffer.from('Привет\n{}\n');
  assert.deepEqual(await collect([bytes.subarray(0,1),bytes.subarray(1,5),bytes.subarray(5)],32),['Привет','{}']);
  await assert.rejects(collect([Buffer.alloc(10),Buffer.alloc(10)],16),/MCP_FRAME_TOO_LARGE/);
  await assert.rejects(collect([Buffer.from('{}')],16),/MCP_TRUNCATED_FRAME/);
});

test('queued MCP cancellation never executes a cancelled write; in-flight effect settles',async()=>{
  let release,started;
  const gate=new Promise(r=>release=r),entered=new Promise(r=>started=r);
  const invoked=[],responses=[];
  const requestLine=(id)=>JSON.stringify({jsonrpc:'2.0',id,method:'tools/call',params:{name:'commit_import'}})+'\n';
  async function* input(){
    yield Buffer.from(requestLine(1));await entered;
    yield Buffer.from(requestLine(2)+JSON.stringify({jsonrpc:'2.0',method:'notifications/cancelled',params:{requestId:2}})+'\n'+JSON.stringify({jsonrpc:'2.0',method:'notifications/cancelled',params:{requestId:1}})+'\n');
    // Let the reader consume all three frames while request 1 is active.
    await new Promise(resolve=>setImmediate(resolve));release();
  }
  await serveBoundedRequests(input(),async msg=>{invoked.push(msg.id);if(msg.id===1){started();await gate;}return {jsonrpc:'2.0',id:msg.id,result:{status:'settled'}};},async r=>responses.push(r));
  assert.deepEqual(invoked,[1]);assert.deepEqual(responses.map(r=>r.id),[1]);
});
