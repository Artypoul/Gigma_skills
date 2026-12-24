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
  const book={provider:'synthetic',fileId:'copy',version:'1',sheets:[{id:'sheet',title:'Copy',rowCount:5,columnCount:columns,rows:Array.from({length:5},(_,i)=>({index:i+1,hidden:false,cells:Array.from({length:columns},(_,c)=>({column:c+1,value:null,formula:null,type:'blank',style:'keep'}))}))}]};
  const template=[],put=(row,column,value)=>Object.assign(book.sheets[0].rows[row-1].cells[column-1],{value,type:typeof value});
  for(const [d,date] of m.calendar.filter(x=>x.rowKey===r.entries[0].rowKey).map(x=>x.date).entries()){
    put(1,d+1,date);template.push({kind:'date-header',sheetId:'sheet',row:1,column:d+1,date});
  }
  for(const [i,s] of r.entries.entries()){
    const row=i+2;
    put(row,6,s.name);put(row,7,s.class);
    template.push({kind:'student-name',sheetId:'sheet',row,column:6,rowKey:s.rowKey},{kind:'student-class',sheetId:'sheet',row,column:7,rowKey:s.rowKey});
    for(const [d,date] of m.calendar.filter(x=>x.rowKey===s.rowKey).map(x=>x.date).entries())template.push({kind:'daily',sheetId:'sheet',row,column:d+1,headerRow:1,rowKey:s.rowKey,date});
    template.push({kind:'student',sheetId:'sheet',row,column:4,rowKey:s.rowKey,metric:'absences'},{kind:'student',sheetId:'sheet',row,column:5,rowKey:s.rowKey,metric:'visits'});
  }
  template.push({kind:'report',sheetId:'sheet',row:5,column:1});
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
  assert.equal(f.book.sheets[0].rows[1].cells[3].value,2);
  assert.equal(JSON.parse(f.book.sheets[0].rows[4].cells[0].value).totals.meals,3);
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

test('approved date segments select donor class at each day and reject retroactive contradictions',t=>{
  const {db,actor,reg,roster,stage}=setup(t),op=actor('operator'),p=roster();
  p.rows[1].class='7 B';
  p.membershipDecisions=[{rowKey:'a',segments:[{start:p.start,end:'2026-11-02',class:'7 A',ref:'transfer-before'},{start:'2026-11-03',end:p.end,class:'7 B',ref:'transfer-after'}]}];
  const r=op.commit(stage(reg('roster',p)));
  assert.equal(r.status,'approved');
  const m=month(r);
  m.observations[1].class='7 B';m.observations[2].class='7 B';
  const j=op.commit(stage(reg('month',m)));
  assert.equal(j.status,'reconciled');assert.equal(j.report.totals.absences,3);
  assert.deepEqual(db.prepare('SELECT m.start,c.normalized FROM memberships m JOIN classes c ON c.school_id=m.school_id AND c.id=m.class_id WHERE m.student_id=? ORDER BY m.start').all(r.entries[0].studentId).map(x=>[x.start,x.normalized]),[['2026-11-01','7 a'],['2026-11-03','7 b']]);
  const bad=structuredClone(p);bad.membershipDecisions[0].segments[1].start='2026-11-04';
  assert.throws(()=>op.prepare(reg('roster',bad,'bad-transfer')),/INVALID_MEMBERSHIP_DECISION/);
  const retro=roster();const next=op.commit(stage(reg('roster',retro,'roster','2')));
  assert.equal(next.entries[0].issue,'MEMBERSHIP_REVIEW_REQUIRED');
  assert.deepEqual(op.readJournal(j.versionId),j);
});
test('same names with distinct trusted IDs in the same namespace remain distinct',t=>{
  const {actor,reg,roster,stage}=setup(t),op=actor('operator'),p=roster();
  p.rows[2].name=p.rows[1].name;
  const r=op.commit(stage(reg('roster',p)));
  assert.equal(r.status,'approved');assert.notEqual(r.entries[0].studentId,r.entries[1].studentId);
  const replay=op.commit(stage(reg('roster',p,'roster','2')));
  assert.deepEqual(replay.entries.map(e=>e.studentId),r.entries.map(e=>e.studentId));
});
test('export rejects shifted recipient or date before staging and never clears conflicting old marks',async t=>{
  const f=exportFixture(t),rows=f.book.sheets[0].rows;
  const a=rows[1].cells[5],b=rows[2].cells[5],old=a.value;
  a.value=b.value;
  await assert.rejects(f.operator.prepare(f.j.versionId,f.targetId),/EXPORT_ROW_IDENTITY_MISMATCH/);
  a.value=old;
  const date=rows[0].cells[0],saved=date.value;date.value='2026-11-04';
  await assert.rejects(f.operator.prepare(f.j.versionId,f.targetId),/EXPORT_DATE_ANCHOR_MISMATCH/);
  date.value=saved;
  rows[1].cells[1].value=1; // source says P, but target has a manual absence
  await assert.rejects(f.operator.prepare(f.j.versionId,f.targetId),/EXPORT_EXISTING_DAILY_CONFLICT/);
  assert.equal(f.writes(),0);
  assert.equal(rows[1].cells[1].value,1);
});
test('export requires physical anchors, not just trusted coordinates',async t=>{
  const f=exportFixture(t);
  const other='unanchored';
  const target=registerSyntheticCopy(f.db,{school:'school',provider:'synthetic',fileId:other,template:f.template.filter(m=>m.kind!=='student-name'),actors:['operator','reviewer'],copyOnly:true});
  const provider={read:async()=>({...structuredClone(f.book),fileId:other}),writeCells:async()=>assert.fail('write forbidden')};
  const op=new ExportService(f.db,{school:'school',actor:'operator'},new Map([['synthetic',provider]]));
  await assert.rejects(op.prepare(f.j.versionId,target),/EXPORT_ROW_ANCHOR_REQUIRED/);
});

test('an additional unresolved identity donor blocks otherwise complete reconciliation',t=>{
  const {actor,reg,roster,stage}=setup(t),op=actor('operator'),r=op.commit(stage(reg('roster',roster()))),m=month(r);
  m.observations.push({...m.observations[1],raw:null,complete:false,identityConflict:true,originRef:'unidentified physical cell',ref:'identity-candidate'});
  m.forecasts=[{date:'2026-11-03',from:'2026-11-02',ref:'forecast'}];
  const v=op.commit(stage(reg('month',m)));
  assert.equal(v.status,'partial');assert.equal(v.report.totals.attendanceConflicts,1);
  assert.equal(v.report.comparison.difference,null);assert.equal(v.report.forecast.cells.length,0);
  assert.equal(op.journalPage(v.versionId).sourceIssues[0].code,'IDENTITY_DONOR_CONFLICT');
});

test('registration replay checks the original ACL rather than silently ignoring changed access',t=>{
  const {reg,roster}=setup(t),p=roster();
  const id=reg('roster',p,'same','1',['operator','reviewer']);
  assert.equal(reg('roster',p,'same','1',['reviewer','operator']),id);
  assert.throws(()=>reg('roster',p,'same','1',['operator','reviewer','reader']),/SOURCE_ACCESS_CONFLICT/);
  assert.throws(()=>reg('roster',p,'same','1',['operator']),/SOURCE_ACCESS_CONFLICT/);
});
test('wrong-class identity uncertainty cannot be masked by a matched donor',t=>{
  const {actor,reg,roster,stage}=setup(t),op=actor('operator'),r=op.commit(stage(reg('roster',roster()))),m=month(r);
  m.observations.push({...m.observations[1],class:'7 B',raw:null,complete:false,identityConflict:true,originRef:'unidentified physical cell',ref:'identity-wrong-class'});
  const v=op.commit(stage(reg('month',m)));
  assert.equal(v.status,'partial');assert.equal(v.report.totals.attendanceConflicts,1);
  assert.equal(op.journalPage(v.versionId).sourceIssues[0].code,'IDENTITY_DONOR_CONFLICT');
});
test('source discovery is scoped; staging is retry-safe; interrupted readback can resume by import ID',t=>{
  const {db,actor,reg,roster,stage}=setup(t),op=actor('operator');
  const source=reg('roster',roster(),'private','1',['operator','reviewer']);
  const p=op.prepare(source);assert.deepEqual(op.prepare(source),p);
  assert.equal(op.listSources('roster').rows[0].sourceVersionId,source);
  assert.deepEqual(actor('reader').listSources().rows,[]);
  assert.deepEqual(actor('operator','other').listSources().rows,[]);
  assert.throws(()=>op.verifyImport(p.importId),/IMPORT_NOT_COMMITTED/);
  const r=op.commit(stage(source)),m=month(r),ms=reg('month',m,'month','1',['operator','reviewer','reader']);
  assert.deepEqual(actor('reader').listSources('month').rows,[]);
  const req=stage(ms);
  // Crash/failure between durable import and the first verified report.
  db.exec("CREATE TRIGGER test_interrupt BEFORE INSERT ON journal_reports BEGIN SELECT RAISE(ABORT,'test'); END");
  assert.throws(()=>op.commit(req),/COMMIT_READBACK_UNVERIFIED_RETRY_SAME_KEY/);
  assert.equal(op.runStatus(req.importId).status,'verification-pending');
  assert.equal(op.prepare(ms).status,'verification-pending');
  assert.equal(op.listSources('month').rows[0].status,'verification-pending');
  db.exec('DROP TRIGGER test_interrupt');
  assert.throws(()=>actor('reviewer').verifyImport(req.importId),/ACCESS_DENIED/);
  const result=op.verifyImport(req.importId);
  assert.equal(result.status,'reconciled');assert.equal(op.runStatus(req.importId).status,'committed');
  assert.deepEqual(op.commit(req),result);
  assert.equal(db.prepare('SELECT count(*) n FROM journals').get().n,1);
});

test('trusted evidence revisions preserve original facts and reject stale branches',t=>{
  const {db,actor,reg,roster,stage}=setup(t),op=actor('operator'),r=op.commit(stage(reg('roster',roster()))),m=month(r);
  const old=op.commit(stage(reg('month',m))),actors=['operator','reviewer','reader'];
  const req={baseJournalId:old.versionId,sourceRef:'reviewed cafeteria evidence',actors,updates:{corrections:[{key:'a',date:'2026-11-02',absence:0,ref:'approved correction'}],control:{...m.control,value:4,ref:'new control'}}};
  assert.throws(()=>actor('reader').registerMealEvidence(req),/ACCESS_DENIED/);
  const one=op.registerMealEvidence(req);assert.deepEqual(op.registerMealEvidence(req),one);
  const other=op.registerMealEvidence({...req,sourceRef:'alternate decision',updates:{control:{...m.control,value:2,ref:'another count'}}});
  const stale=stage(other.sourceVersionId);
  const changed=op.commit(stage(one.sourceVersionId));
  assert.equal(changed.status,'reconciled');assert.equal(changed.report.totals.absences,2);assert.equal(changed.report.totals.meals,4);
  assert.deepEqual(op.readJournal(old.versionId),old);
  assert.throws(()=>op.commit(stale),/STALE_PLAN|STALE_EVIDENCE_BASE/);
  assert.throws(()=>op.prepare(other.sourceVersionId),/STALE_EVIDENCE_BASE/);
  assert.deepEqual(op.registerMealEvidence(req),one);
  assert.throws(()=>op.registerMealEvidence({...req,sourceRef:'stale third decision'}),/STALE_EVIDENCE_BASE/);
  assert.throws(()=>op.registerMealEvidence({...req,baseJournalId:changed.versionId,updates:{observations:[]}}),/INVALID_EVIDENCE_REVISION/);
  const next=op.registerMealEvidence({baseJournalId:changed.versionId,sourceRef:'direct meal record',actors,updates:{mealFacts:[{key:'a',date:'2026-11-02',meal:0,ref:'direct no meal'}],control:{...m.control,value:3,ref:'verified count'}}});
  const v=op.commit(stage(next.sourceVersionId));
  assert.equal(v.status,'reconciled');assert.equal(v.report.totals.absences,2);assert.equal(v.report.totals.meals,3);
  assert.equal(db.prepare('SELECT count(*) n FROM journals').get().n,3);
});
test('class summary uses date-specific membership, matches journal totals and retains unresolved rows',t=>{
  const {actor,reg,roster,stage}=setup(t),op=actor('operator'),p=roster();
  p.rows[1].class='7 B';
  p.membershipDecisions=[{rowKey:'a',segments:[{start:p.start,end:'2026-11-02',class:'7 A',ref:'transfer-before'},{start:'2026-11-03',end:p.end,class:'7 B',ref:'transfer-after'}]}];
  const r=op.commit(stage(reg('roster',p))),m=month(r);
  m.observations[1].class='7 B';m.observations[2].class='7 B';
  const j=op.commit(stage(reg('month',m))),summary=actor('reader').classSummary(j.versionId);
  assert.equal(summary.totalClasses,2);assert.equal(summary.totals.meals,3);assert.equal(summary.totals.absences,3);
  const a=summary.rows.find(x=>x.className==='7 A'),b=summary.rows.find(x=>x.className==='7 B');
  assert.equal(a.byDate[0].absences,1);assert.equal(b.byDate[0].date,'2026-11-03');
  assert.equal(b.totals.absences,1);assert.equal(b.totals.visits,1);
  assert.equal(actor('reader').classSummary(j.versionId,0,1).nextOffset,1);
  assert.throws(()=>actor('reader','other').classSummary(j.versionId),/ACCESS_DENIED/);
  const unresolved=roster('new');unresolved.rows[1].name=null;
  const r2=op.commit(stage(reg('roster',unresolved,'other-roster')));
  const m2=month(r2);m2.observations=m2.observations.filter(o=>o.studentId!==null);
  const j2=op.commit(stage(reg('month',m2,'other-month')));
  const unknown=op.classSummary(j2.versionId).rows.find(x=>x.classId===null);
  assert.equal(unknown.totals.attendanceUnknown,3);assert.equal(unknown.totals.fullMeals,null);
});

test('numbered report slots reconstruct the exact JSON and reject gaps before writing',async t=>{
  const f=exportFixture(t),id='chunked';
  const base=f.template.map(m=>m.kind==='report'?{...m,part:1}:m);
  const template=[...base,{kind:'report',sheetId:'sheet',row:5,column:2,part:2}];
  const book={...structuredClone(f.book),fileId:id};
  const target=registerSyntheticCopy(f.db,{school:'school',provider:'synthetic',fileId:id,template,actors:['operator','reviewer'],copyOnly:true});
  const provider={read:async()=>structuredClone(book),writeCells:async(id,changes)=>{for(const e of changes){const c=book.sheets[0].rows[e.row-1].cells[e.column-1];c.value=e.value;c.type=e.value===null?'blank':typeof e.value;}book.version='2';}};
  const providers=new Map([['synthetic',provider]]),operator=new ExportService(f.db,{school:'school',actor:'operator'},providers),reviewer=new ExportService(f.db,{school:'school',actor:'reviewer'},providers);
  const p=await operator.prepare(f.j.versionId,target),a=reviewer.approve(p.planId,p.planHash);
  assert.equal((await operator.apply({...p,...a,idempotencyKey:'numbered'})).status,'verified');
  assert.deepEqual(JSON.parse(book.sheets[0].rows[4].cells.slice(0,2).map(c=>c.value??'').join('')),f.j.report);
  const invalid=registerSyntheticCopy(f.db,{school:'school',provider:'synthetic',fileId:'bad-chunks',template:template.map(m=>m.part===2?{...m,part:3}:m),actors:['operator','reviewer'],copyOnly:true});
  const bad=new ExportService(f.db,{school:'school',actor:'operator'},new Map([['synthetic',{...provider,read:async()=>({...structuredClone(book),fileId:'bad-chunks'})}]]));
  await assert.rejects(bad.prepare(f.j.versionId,invalid),/REPORT_MAPPING_REQUIRED/);
});


test('a matched class cannot hide a contradictory stable-ID observation from another class',t=>{
  const {actor,reg,roster,stage}=setup(t),op=actor('operator'),r=op.commit(stage(reg('roster',roster()))),m=month(r);
  m.observations.push({...m.observations[1],class:'7 B',raw:8,ref:'stable-id-wrong-class'});
  const v=op.commit(stage(reg('month',m)));
  assert.equal(v.status,'partial');assert.equal(v.report.totals.attendanceConflicts,1);
  assert.equal(v.report.comparison.difference,null);
  assert.equal(op.journalPage(v.versionId).sourceIssues[0].code,'WRONG_CLASS_DONOR');
});


test('error cells and formulas without cached values cannot pass as empty export cells',async t=>{
  const f=exportFixture(t),c=f.book.sheets[0].rows[1].cells[1],saved=structuredClone(c);
  c.type='error';c.value=null;
  await assert.rejects(f.operator.prepare(f.j.versionId,f.targetId),/EXPORT_UNVERIFIED_CELL/);
  Object.assign(c,saved,{formula:'=MISSING()',value:null});
  await assert.rejects(f.operator.prepare(f.j.versionId,f.targetId),/EXPORT_UNVERIFIED_CELL/);
  Object.assign(c,saved);
  f.book.sheets[0].rows[0].cells[0].value='2026-11-02Tgarbage';
  await assert.rejects(f.operator.prepare(f.j.versionId,f.targetId),/EXPORT_DATE_ANCHOR_MISMATCH/);
  assert.equal(f.writes(),0);
});

test('export readback refuses provider errors with a deceptively matching null value',async t=>{
  const f=exportFixture(t),provider=f.providers.get('synthetic'),original=provider.writeCells;
  provider.writeCells=async(...args)=>{await original(...args);const c=f.book.sheets[0].rows[1].cells[1];c.type='error';c.value=null;};
  const v=await f.operator.apply(await f.prepare());
  assert.equal(v.status,'effect_unknown');assert.equal(f.writes(),1);
  assert.equal(f.operator.status(v.operationId).status,'effect_unknown');
});

function reviseExportJournal(f){
  const op=new SchoolMealsStore(f.db,{school:'school',actor:'operator'});
  const reviewer=new SchoolMealsStore(f.db,{school:'school',actor:'reviewer'});
  const payload=JSON.parse(f.db.prepare('SELECT s.payload FROM journals j JOIN sources s ON s.school_id=j.school_id AND s.id=j.source_id WHERE j.school_id=? AND j.id=?').get('school',f.j.versionId).payload);
  payload.observations[0].raw=null;payload.control.value=4;
  const source=registerSyntheticSource(f.db,{school:'school',sourceKey:'month',version:'2',kind:'month',payload,actors:['operator','reviewer','reader']});
  const p=op.prepare(source),a=reviewer.approve(p.importId,p.planHash);
  return op.commit({...p,...a,idempotencyKey:'superseding'});
}
test('superseding a journal invalidates an approved export without consuming approval',async t=>{
  const f=exportFixture(t),req=await f.prepare(),next=reviseExportJournal(f);
  assert.equal(next.report.totals.absences,2);
  assert.equal(next.report.totals.meals,4);
  const result=await f.operator.apply(req);
  assert.equal(result.status,'stale');assert.equal(result.code,'STALE_JOURNAL');assert.equal(f.writes(),0);
  assert.equal(f.db.prepare('SELECT count(*) n FROM export_locks').get().n,0);
  assert.equal(f.db.prepare('SELECT consumed FROM export_approvals WHERE id=?').get(req.approvalId).consumed,null);
  assert.deepEqual(await f.operator.apply(req),result);
});

test('target lock and revoked approver stop dispatch after asynchronous preflight',async t=>{
  const f=exportFixture(t),req=await f.prepare();
  const provider=f.providers.get('synthetic'),originalRead=provider.read;
  let release,entered;
  const paused=new Promise(r=>release=r),ready=new Promise(r=>entered=r);
  provider.read=async()=>{entered();await paused;return originalRead();};
  const first=f.operator.apply(req);await ready;
  await assert.rejects(f.operator.apply({...req,idempotencyKey:'parallel'}),/TARGET_LOCKED/);
  f.db.prepare('DELETE FROM roles WHERE school_id=? AND actor_id=?').run('school','reviewer');
  release();
  assert.equal((await first).status,'blocked');assert.equal(f.writes(),0);
  assert.equal(f.db.prepare('SELECT count(*) n FROM export_locks').get().n,0);
  assert.equal(f.db.prepare('SELECT consumed FROM export_approvals WHERE id=?').get(req.approvalId).consumed,null);
});

test('journal changes during export preparation and before approval cannot create a usable plan',async t=>{
  const during=exportFixture(t),provider=during.providers.get('synthetic'),originalRead=provider.read;
  provider.read=async()=>{reviseExportJournal(during);return originalRead();};
  await assert.rejects(during.operator.prepare(during.j.versionId,during.targetId),/STALE_JOURNAL/);
  assert.equal(during.db.prepare('SELECT count(*) n FROM export_plans').get().n,0);
  const later=exportFixture(t),plan=await later.operator.prepare(later.j.versionId,later.targetId);
  reviseExportJournal(later);
  assert.throws(()=>later.reviewer.approve(plan.planId,plan.planHash),/STALE_JOURNAL/);
  assert.equal(later.db.prepare('SELECT count(*) n FROM export_approvals').get().n,0);
  assert.equal(during.writes()+later.writes(),0);
});

test('journal changes during asynchronous export preflight are stale and historical export can be freshly approved',async t=>{
  const f=exportFixture(t),req=await f.prepare(),provider=f.providers.get('synthetic'),originalRead=provider.read;
  provider.read=async()=>{provider.read=originalRead;reviseExportJournal(f);return originalRead();};
  const stale=await f.operator.apply(req);
  assert.equal(stale.status,'stale');assert.equal(stale.code,'STALE_JOURNAL');assert.equal(f.writes(),0);
  assert.equal(f.db.prepare('SELECT count(*) n FROM export_locks').get().n,0);
  assert.equal(f.db.prepare('SELECT consumed FROM export_approvals WHERE id=?').get(req.approvalId).consumed,null);
  provider.read=originalRead;
  const fresh=await f.prepare(),payload=JSON.parse(f.db.prepare('SELECT payload FROM export_plans WHERE id=?').get(fresh.planId).payload);
  assert.equal(payload.contract,3);assert.equal(payload.journalHead,2);
  assert.equal((await f.operator.apply(fresh)).status,'verified');assert.equal(f.writes(),1);
  assert.equal(f.book.sheets[0].rows[1].cells[0].value,1);
  assert.equal(JSON.parse(f.book.sheets[0].rows[4].cells[0].value).totals.absences,3);
});

test('journal changes preserve completed retries and settlement recovery across restart',async t=>{
  const complete=exportFixture(t),request=await complete.prepare(),verified=await complete.operator.apply(request);
  reviseExportJournal(complete);
  assert.deepEqual(await complete.operator.apply(request),verified);assert.equal(complete.writes(),1);
  const pending=exportFixture(t),retry=await pending.prepare();pending.setMode('lost');
  const unknown=await pending.operator.apply(retry);assert.equal(unknown.status,'effect_unknown');
  reviseExportJournal(pending);
  const db=openDatabase(pending.file);
  try{
    const operator=new ExportService(db,{school:'school',actor:'operator'},pending.providers);
    const reviewer=new ExportService(db,{school:'school',actor:'reviewer'},pending.providers);
    assert.deepEqual(await operator.apply(retry),{operationId:unknown.operationId,status:'effect_unknown'});assert.equal(pending.writes(),1);
    const recovered=await reviewer.recover(unknown.operationId,{settled:true,receipt:'settled-old-journal'});
    assert.equal(recovered.status,'verified');assert.deepEqual(await operator.apply(retry),recovered);
    assert.equal(pending.writes(),1);
  }finally{db.close();}
});

test('legacy export plans require restaging while their settled operations remain recoverable',async t=>{
  const f=exportFixture(t),fresh=await f.prepare();
  const stored=f.db.prepare('SELECT * FROM export_plans WHERE id=?').get(fresh.planId);
  const payload=JSON.parse(stored.payload);payload.contract=2;delete payload.journalHead;
  const planId='legacy-plan',approvalId='legacy-approval',planHash='c'.repeat(64);
  // Migration fixture: these immutable rows represent a previously persisted v2 plan.
  f.db.prepare('INSERT INTO export_plans VALUES(?,?,?,?,?,?,?)').run(stored.school_id,planId,stored.actor_id,stored.target_id,stored.journal_id,planHash,JSON.stringify(payload));
  f.db.prepare('INSERT INTO export_approvals VALUES(?,?,?,?,?,?,NULL)').run('school',approvalId,planId,'reviewer',planHash,Date.now()+900000);
  assert.throws(()=>f.reviewer.approve(planId,planHash),/EXPORT_PLAN_UPGRADE_REQUIRED/);
  const request={planId,planHash,approvalId,idempotencyKey:'legacy-retry'};
  await assert.rejects(f.operator.apply(request),/EXPORT_PLAN_UPGRADE_REQUIRED/);
  assert.equal(f.writes(),0);assert.equal(f.db.prepare('SELECT count(*) n FROM export_operations').get().n,0);
  const operationId='legacy-operation';
  f.db.prepare('INSERT INTO export_operations VALUES(?,?,?,?,?,?,?,?,?,NULL)').run('school',operationId,'operator',request.idempotencyKey,planId,approvalId,planHash,stored.target_id,'effect_unknown');
  f.db.prepare('INSERT INTO export_locks VALUES(?,?,?)').run('school',stored.target_id,operationId);
  f.db.prepare('UPDATE export_approvals SET consumed=? WHERE id=?').run(Date.now(),approvalId);
  const changes=payload.effects.filter(e=>e.write).map(({sheetId,row,column,value})=>({sheetId,row,column,value}));
  await f.providers.get('synthetic').writeCells('copy',changes,payload.before.version);
  reviseExportJournal(f);
  assert.equal((await f.operator.apply(request)).status,'effect_unknown');assert.equal(f.writes(),1);
  const recovered=await f.reviewer.recover(operationId,{settled:true,receipt:'legacy-provider-settled'});
  assert.equal(recovered.status,'verified');assert.deepEqual(await f.operator.apply(request),recovered);assert.equal(f.writes(),1);
});

test('export rejects ranged formula and merged semantics before staging any write',async t=>{
  const f=exportFixture(t);
  for(const property of ['formulaRange','mergedRange']){
    const metadata={anchor:'A1',ref:'A1:H5',...(property==='formulaRange'?{kind:'array'}:{})};
    for(const [row,column,error] of [[1,1,'EXPORT_ANCHOR_MISMATCH'],[2,6,'EXPORT_ANCHOR_MISMATCH'],[2,1,'EXPORT_UNVERIFIED_CELL'],[2,4,'EXPORT_UNVERIFIED_CELL'],[5,1,'EXPORT_UNVERIFIED_CELL']]){
      const cell=f.book.sheets[0].rows[row-1].cells[column-1];cell[property]=metadata;
      await assert.rejects(f.operator.prepare(f.j.versionId,f.targetId),new RegExp(error));
      delete cell[property];
    }
    const header=f.template.find(m=>m.kind==='date-header'),month=f.book.sheets[0].rows[4].cells[7];
    header.monthCell={row:5,column:8};month.value='2026-11';month.type='string';month[property]=metadata;
    // Targets freeze their own mapping, so register this distinct copy contract.
    const fileId='month-anchor-'+property,targetId=registerSyntheticCopy(f.db,{school:'school',provider:'synthetic',fileId,template:f.template,actors:['operator','reviewer'],copyOnly:true});
    const provider=f.providers.get('synthetic'),original=provider.read;
    provider.read=async()=>({...await original(),fileId});
    await assert.rejects(f.operator.prepare(f.j.versionId,targetId),/EXPORT_DATE_ANCHOR_MISMATCH/);
    provider.read=original;delete header.monthCell;delete month[property];month.value=null;month.type='blank';
  }
  assert.equal(f.writes(),0);
  assert.equal(f.db.prepare('SELECT count(*) n FROM export_plans').get().n,0);
  assert.equal(f.db.prepare('SELECT count(*) n FROM export_operations').get().n,0);
});

test('uncommitted source snapshots cannot supersede newer registered lineage or newer approved exact scope',t=>{
  const {db,actor,reg,roster,stage}=setup(t),op=actor('operator');
  const stale=reg('roster',roster(),'physical-roster','first'),staged=stage(stale);
  const latest=reg('roster',roster(),'physical-roster','second');
  assert.throws(()=>op.prepare(stale),/STALE_SOURCE/);
  assert.throws(()=>op.commit(staged),/STALE_SOURCE/);
  const r=op.commit(stage(latest));assert.equal(r.status,'approved');
  assert.equal(db.prepare('SELECT count(*) n FROM rosters').get().n,1);
  const m=month(r),older=reg('month',m,'old-batch','1');
  const newer=reg('month',{...m,control:{...m.control,value:2}},'new-batch','1');
  const receipt=op.commit(stage(newer));assert.equal(receipt.status,'difference');
  assert.throws(()=>op.prepare(older),/STALE_SOURCE/);
  assert.equal(db.prepare('SELECT count(*) n FROM journals').get().n,1);
  assert.equal(op.prepare(newer).versionId,receipt.versionId);
  assert.equal(op.health().status,'ready');
});
