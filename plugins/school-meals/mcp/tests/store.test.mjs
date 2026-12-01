import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { openDatabase } from '../src/db/sqlite.mjs';
import { SchoolMealsStore, provisionSchool, registerSyntheticSource } from '../src/store.mjs';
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
