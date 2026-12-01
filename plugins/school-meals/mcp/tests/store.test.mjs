import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { ExportService, registerSyntheticCopy, forbidExportTarget } from '../src/exports/service.mjs';
import { openDatabase } from '../src/db/sqlite.mjs';
import { SchoolMealsStore, provisionSchool, registerAcademicYear, registerSyntheticSource } from '../src/store.mjs';
function setup(t){
  const dir=mkdtempSync(join(tmpdir(),'school-meals-')),file=join(dir,'school.sqlite'),db=openDatabase(file);
  const actors=[{actor:'operator',role:'operator'},{actor:'reviewer',role:'approver'},{actor:'reader',role:'reader'}];
  provisionSchool(db,{school:'school',actors,year:'2026',start:'2026-09-01',end:'2027-06-30'});
  provisionSchool(db,{school:'other',actors,year:'2026',start:'2026-09-01',end:'2027-06-30'});
  const actor=(name,school='school',conn=db)=>new SchoolMealsStore(conn,{school,actor:name});
  const reg=(kind,payload,sourceKey=kind,version='1',access=actors.map(x=>x.actor))=>registerSyntheticSource(db,{school:'school',sourceKey,version,kind,payload,actors:access});
  const roster=(suffix='')=>({year:'2026',category:'benefit',mealType:'lunch',start:'2026-11-01',end:'2026-11-30',inventory:['header','a','b'],rows:[{rowKey:'header',kind:'service'},{rowKey:'a',kind:'student',name:'Synthetic A'+suffix,class:'7 A',namespace:'test',externalId:'a'+suffix},{rowKey:'b',kind:'student',name:'Synthetic B'+suffix,class:'7 A',namespace:'test',externalId:'b'+suffix}]});
  const stage=(source,op=actor('operator'))=>{const p=op.prepare(source),a=actor('reviewer').approve(p.importId,p.planHash);return {importId:p.importId,planHash:p.planHash,approvalId:a.approvalId,idempotencyKey:'key_'+p.importId};};
  t.after(()=>{db.close();rmSync(dir,{recursive:true,force:true});});
  return {db,file,actor,reg,roster,stage};
}
test('SQLite registry: exact inventory, separate approval, school isolation, replay, restart',t=>{
  const {db,file,actor,reg,roster,stage}=setup(t),op=actor('operator');
  const incomplete=roster();incomplete.rows.pop();assert.throws(()=>op.prepare(reg('roster',incomplete,'incomplete')),/INCOMPLETE_SOURCE_INVENTORY/);
  const source=reg('roster',roster()),p=op.prepare(source);
  assert.throws(()=>op.approve(p.importId,p.planHash),/ACCESS_DENIED/);
  assert.throws(()=>actor('operator','other').prepare(source),/ACCESS_DENIED/);
  const req=stage(source),r=op.commit(req);
  assert.equal(r.status,'approved');assert.equal(r.rows,2);assert.equal(r.unresolved,0);
  assert.deepEqual(op.commit(req),r);
  assert.throws(()=>op.commit({...req,approvalId:'different'}),/IDEMPOTENCY_CONFLICT/);
  assert.throws(()=>actor('reader','other').readRoster(r.versionId),/ACCESS_DENIED/);
  assert.throws(()=>db.prepare('DELETE FROM roster_entries').run(),/IMMUTABLE_HISTORY/);
  const reopened=openDatabase(file);try{assert.deepEqual(actor('reader','school',reopened).readRoster(r.versionId),r);}finally{reopened.close();}
});
test('two connections: stale approval cannot overwrite, retry is one version',t=>{
  const {db,file,actor,reg,roster,stage}=setup(t),op=actor('operator'),other=openDatabase(file);
  try{
    const req1=stage(reg('roster',roster(),'first')),req2=stage(reg('roster',roster('2'),'second'));
    const r=op.commit(req1);
    assert.throws(()=>actor('operator','school',other).commit(req2),/STALE_PLAN/);
    assert.deepEqual(actor('operator','school',other).commit(req1),r);
    assert.equal(db.prepare('SELECT count(*) n FROM rosters').get().n,1);
    assert.equal(db.prepare('SELECT count(*) n FROM students').get().n,2);
  }finally{other.close();}
});
test('ambiguous identities are retained; independent rows proceed',t=>{
  const {actor,reg,roster,stage}=setup(t),p=roster();
  p.rows[1].name=p.rows[2].name;delete p.rows[1].namespace;delete p.rows[1].externalId;
  p.rows.push({rowKey:'c',kind:'student',name:'Synthetic C',class:'7 B',namespace:'test',externalId:'c'});p.inventory.push('c');
  const r=actor('operator').commit(stage(reg('roster',p)));
  assert.equal(r.status,'partial');assert.equal(r.rows,3);assert.equal(r.unresolved,2);assert.ok(r.entries[2].studentId);
});
function month(r){
  const dates=['2026-11-02','2026-11-03','2026-11-04'];
  const scope={roster:r.versionId,start:dates[0],end:dates[2],category:'benefit',mealType:'lunch',unit:'meal-per-student-date'};
  return {rosterId:r.versionId,start:dates[0],end:dates[2],attendanceDrivesMeal:true,attendanceRuleRef:'agreed-rule',calendar:r.entries.flatMap(e=>dates.map(date=>({rowKey:e.rowKey,date,eligible:true,ref:e.rowKey+'/'+date}))),observations:r.entries.flatMap((e,i)=>dates.map((date,j)=>({studentId:e.studentId,class:'7 A',date,raw:[[2,null,8],[null,5,null]][i][j],complete:true,blankIsPresent:true,nIsAbsence:true,ref:e.rowKey+'/'+date}))),control:{scope,value:3,ref:'cafeteria'}};
}
test('month: full grid, canonical counting, independent control, immutable revisions and readback',t=>{
  const {db,actor,reg,roster,stage}=setup(t),op=actor('operator'),r=op.commit(stage(reg('roster',roster()))),m=month(r);
  const req=stage(reg('month',m)),v=op.commit(req);
  assert.equal(v.status,'reconciled');assert.equal(v.report.totals.absences,3);assert.equal(v.report.totals.meals,3);
  assert.equal(db.prepare('SELECT count(*) n FROM journal_cells').get().n,6);
  assert.deepEqual(op.commit(req),v);
  assert.deepEqual(actor('reader').readJournal(v.versionId),v);
  m.control.value=1;
  const v2=op.commit(stage(reg('month',m,'month','2')));
  assert.equal(v2.status,'difference');assert.equal(v2.report.comparison.difference,2);assert.equal(v2.report.totals.absences,3);
  assert.deepEqual(op.readJournal(v.versionId),v);
  assert.throws(()=>db.prepare("UPDATE journal_cells SET value='1'").run(),/IMMUTABLE_HISTORY/);
});
test('missing calendar, missing donor date, wrong scope and source permissions cannot falsely reconcile',t=>{
  const {actor,reg,roster,stage}=setup(t),op=actor('operator'),r=op.commit(stage(reg('roster',roster()))),m=month(r);
  m.calendar.pop();m.observations.shift();m.control.scope.category='different';
  const v=op.commit(stage(reg('month',m,'month','1',['operator','reviewer'])));
  assert.equal(v.status,'partial');assert.equal(v.report.totals.attendanceUnknown,2);assert.equal(v.report.totals.fullMeals,null);
  assert.equal(v.report.comparison.status,'different-scope');assert.throws(()=>actor('reader').readJournal(v.versionId),/ACCESS_DENIED/);
});
test('approval revocation and payload binding',t=>{
  const {db,actor,reg,roster,stage}=setup(t),op=actor('operator'),req=stage(reg('roster',roster()));
  assert.throws(()=>op.commit({...req,planHash:'a'.repeat(64)}),/PLAN_HASH_MISMATCH/);
  db.prepare("DELETE FROM roles WHERE school_id='school' AND actor_id='reviewer'").run();
  assert.throws(()=>op.commit(req),/ACCESS_DENIED/);
  assert.equal(db.prepare('SELECT count(*) n FROM rosters').get().n,0);
});

test('trusted roster identity decision reuses student without inventing a stable external ID',t=>{
  const {db,actor,reg,roster,stage}=setup(t),op=actor('operator'),r=op.commit(stage(reg('roster',roster())));
  const p=roster();for(const row of p.rows.slice(1)){delete row.namespace;delete row.externalId;}
  p.identityDecisions=r.entries.map(e=>({rowKey:e.rowKey,studentId:e.studentId,ref:'trusted-confirmation/'+e.rowKey}));
  const next=op.commit(stage(reg('roster',p,'roster','2')));
  assert.equal(next.status,'approved');assert.deepEqual(next.entries.map(e=>e.studentId),r.entries.map(e=>e.studentId));
  assert.equal(db.prepare('SELECT count(*) n FROM students').get().n,2);
});

function exportFixture(t){
  const {db,file,actor,reg,roster,stage}=setup(t),op=actor('operator'),r=op.commit(stage(reg('roster',roster()))),m=month(r);
  const j=op.commit(stage(reg('month',m,'month')));
  let version=1,writeCount=0,mode='ok';
  const columns=8;
  const book={provider:'synthetic',fileId:'copy',version:'1',sheets:[{id:'sheet',title:'Copy',rowCount:4,columnCount:columns,rows:Array.from({length:4},(_,i)=>({index:i+1,hidden:false,cells:Array.from({length:columns},(_,c)=>({column:c+1,value:null,formula:null,type:'blank',style:'keep'}))}))}]};
  const template=[];
  for(const [i,s] of r.entries.entries()){
    for(const [d,date] of m.calendar.filter(x=>x.rowKey===s.rowKey).map(x=>x.date).entries())template.push({kind:'daily',sheetId:'sheet',row:i+1,column:d+1,rowKey:s.rowKey,date});
    template.push({kind:'student',sheetId:'sheet',row:i+1,column:4,rowKey:s.rowKey,metric:'absences'},{kind:'student',sheetId:'sheet',row:i+1,column:5,rowKey:s.rowKey,metric:'visits'});
  }
  template.push({kind:'report',sheetId:'sheet',row:4,column:1});
  const provider={async read(){return structuredClone(book);},async writeCells(id,changes,expectedVersion){
    assert.equal(id,'copy');assert.equal(expectedVersion,book.version);writeCount++;
    for(const e of changes){const c=book.sheets[0].rows[e.row-1].cells[e.column-1];c.value=e.value;c.type=e.value===null?'blank':typeof e.value;}
    book.version=String(++version);
    if(mode==='lost')throw Error('response lost after apply');
  }};
  const targetId=registerSyntheticCopy(db,{school:'school',provider:'synthetic',fileId:'copy',template,actors:['operator','reviewer','reader'],copyOnly:true});
  const providers=new Map([['synthetic',provider]]),operator=new ExportService(db,{school:'school',actor:'operator'},providers),reviewer=new ExportService(db,{school:'school',actor:'reviewer'},providers);
  const prepare=async()=>{const p=await operator.prepare(j.versionId,targetId),a=reviewer.approve(p.planId,p.planHash);return {...p,...a,idempotencyKey:'exp_'+p.planId};};
  return {db,file,providers,j,book,template,targetId,operator,reviewer,prepare,setMode:v=>mode=v,writes:()=>writeCount};
}
test('export verifies full target, separate approval, retry and immutable historical report',async t=>{
  const f=exportFixture(t),req=await f.prepare(),v=await f.operator.apply(req);
  assert.equal(v.status,'verified');assert.equal(f.writes(),1);assert.deepEqual(await f.operator.apply(req),v);
  assert.equal(f.book.sheets[0].rows[0].cells[3].value,2);
  assert.equal(JSON.parse(f.book.sheets[0].rows[3].cells[0].value).totals.meals,3);
  assert.equal(f.operator.status(v.operationId).status,'verified');
});
test('stale copy and forbidden IDs never dispatch writes',async t=>{
  const f=exportFixture(t),req=await f.prepare();f.book.sheets[0].rows[2].cells[7].value='manual';f.book.version='changed';
  assert.equal((await f.operator.apply(req)).status,'stale');assert.equal(f.writes(),0);
  forbidExportTarget(f.db,{school:'school',provider:'synthetic',fileId:'copy'});
  await assert.rejects(f.operator.prepare(f.j.versionId,f.targetId),/TARGET_FORBIDDEN/);
});
test('lost response keeps durable lock; no blind retry; separate settled readback recovery',async t=>{
  const f=exportFixture(t),req=await f.prepare();f.setMode('lost');
  const first=await f.operator.apply(req);assert.equal(first.status,'effect_unknown');assert.equal(f.writes(),1);
  assert.equal((await f.operator.apply(req)).status,'effect_unknown');assert.equal(f.writes(),1);
  const reopened=openDatabase(f.file);
  try{const restarted=new ExportService(reopened,{school:'school',actor:'operator'},f.providers);assert.equal(restarted.status(first.operationId).status,'effect_unknown');assert.equal((await restarted.apply(req)).status,'effect_unknown');assert.equal(f.writes(),1);}finally{reopened.close();}
  const next=await f.prepare();await assert.rejects(f.operator.apply(next),/TARGET_LOCKED/);
  await assert.rejects(f.reviewer.recover(first.operationId,{settled:false,receipt:'no'}),/PROVIDER_SETTLEMENT_REQUIRED/);
  const recovered=await f.reviewer.recover(first.operationId,{settled:true,receipt:'trusted-provider-confirmation'});
  assert.equal(recovered.status,'verified');assert.equal(f.writes(),1);
  assert.equal((await f.operator.apply(req)).status,'verified');
});

test('copy provider identity cannot be shared across schools and original deny-list is global',async t=>{
  const f=exportFixture(t);
  assert.throws(()=>registerSyntheticCopy(f.db,{school:'other',provider:'synthetic',fileId:'copy',template:f.template,actors:['operator'],copyOnly:true}),/TARGET_ALREADY_REGISTERED/);
  forbidExportTarget(f.db,{school:'other',provider:'synthetic',fileId:'copy'});
  await assert.rejects(f.operator.prepare(f.j.versionId,f.targetId),/TARGET_FORBIDDEN/);
});

test('registry extends overlapping same-class entitlement without changing history and supports next academic year',t=>{
  const {db,actor,reg,roster,stage}=setup(t),op=actor('operator'),first=roster();
  first.end='2026-11-15';
  const r1=op.commit(stage(reg('roster',first)));
  const p=roster();p.start='2026-11-10';
  const r2=op.commit(stage(reg('roster',p,'roster','2')));
  assert.equal(r2.status,'approved');
  assert.deepEqual(r2.entries.map(e=>e.studentId),r1.entries.map(e=>e.studentId));
  for(const table of ['memberships','entitlements']){
    assert.deepEqual(db.prepare('SELECT start,end FROM '+table+' WHERE student_id=? ORDER BY start').all(r1.entries[0].studentId).map(x=>[x.start,x.end]),[['2026-11-01','2026-11-15'],['2026-11-16','2026-11-30']]);
  }
  assert.deepEqual(op.readRoster(r1.versionId),r1);
  const conflict=roster();conflict.rows[1].class='7 B';
  const r3=op.commit(stage(reg('roster',conflict,'roster','3')));
  assert.equal(r3.entries[0].issue,'MEMBERSHIP_REVIEW_REQUIRED');
  registerAcademicYear(db,{school:'school',year:'2027',start:'2027-09-01',end:'2028-06-30'});
  assert.throws(()=>registerAcademicYear(db,{school:'school',year:'bad',start:'2027-06-01',end:'2027-10-01'}),/ACADEMIC_YEAR_OVERLAP/);
  const next=roster();Object.assign(next,{year:'2027',start:'2027-09-01',end:'2027-09-30'});
  for(const row of next.rows.slice(1))row.class='8 A';
  const r4=op.commit(stage(reg('roster',next,'roster','4')));
  assert.equal(r4.status,'approved');assert.deepEqual(r4.entries.map(e=>e.studentId),r1.entries.map(e=>e.studentId));
  assert.deepEqual(op.readRosterForImport(r4.versionId).entries[0].externalIds.map(x=>[x.namespace,x.externalId]),[['test','a']]);
  assert.throws(()=>actor('reader').readRosterForImport(r4.versionId),/ACCESS_DENIED/);
});
test('duplicate and wrong-class donor are conflicts, not forecastable gaps',t=>{
  const {actor,reg,roster,stage}=setup(t),op=actor('operator'),r=op.commit(stage(reg('roster',roster()))),m=month(r);
  m.observations.push({...m.observations[1],raw:8,ref:'duplicate'});
  m.observations[2].class='7 B';
  m.forecasts=[{date:'2026-11-03',from:'2026-11-02',ref:'forecast'},{date:'2026-11-04',from:'2026-11-02',ref:'forecast2'}];
  const v=op.commit(stage(reg('month',m)));
  assert.equal(v.status,'partial');assert.equal(v.report.totals.attendanceConflicts,2);
  assert.equal(v.report.totals.attendanceUnknown,0);assert.equal(v.report.totals.mealConflicts,2);
  assert.equal(v.report.forecast.cells.length,0);assert.equal(v.report.comparison.difference,null);
  assert.deepEqual(op.journalPage(v.versionId).sourceIssues.map(i=>i.code),['DUPLICATE_DONOR','WRONG_CLASS_DONOR']);
  m.corrections=[{key:'a',date:'2026-11-03',absence:0,ref:'reviewed-donor'},{key:'a',date:'2026-11-04',absence:1,ref:'reviewed-class'}];
  const v2=op.commit(stage(reg('month',m,'month','2')));
  assert.equal(v2.status,'reconciled');assert.equal(v2.report.totals.absences,3);
  assert.equal(op.readJournal(v.versionId).status,'partial');
});
