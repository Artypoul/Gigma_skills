import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { openDatabase } from '../src/db/sqlite.mjs';
import { SchoolMealsStore, provisionSchool, registerSyntheticSource } from '../src/store.mjs';

function fixture(t){
  const dir=mkdtempSync(join(tmpdir(),'school-import-integrity-')),file=join(dir,'school.sqlite'),db=openDatabase(file);
  const actors=[{actor:'operator',role:'operator'},{actor:'reviewer',role:'approver'}];let sequence=0;
  for(const school of ['school','other'])provisionSchool(db,{school,actors,year:'2026',start:'2026-09-01',end:'2027-06-30'});
  const store=(actor='operator',school='school',conn=db)=>new SchoolMealsStore(conn,{school,actor});
  const register=(kind,payload,school='school')=>registerSyntheticSource(db,{school,kind,payload,sourceKey:'source-'+(++sequence),version:'1',actors:actors.map(a=>a.actor)});
  const commit=(source,school='school',conn=db)=>{
    const op=store('operator',school,conn),p=op.prepare(source),a=store('reviewer',school,conn).approve(p.importId,p.planHash);
    return op.commit({importId:p.importId,planHash:p.planHash,approvalId:a.approvalId,idempotencyKey:'commit-'+p.importId});
  };
  const roster=()=>({year:'2026',category:'benefit',mealType:'lunch',start:'2026-11-01',end:'2026-11-30',inventory:['a'],rows:[{rowKey:'a',kind:'student',name:'Synthetic Original',class:'7 A',namespace:'school-id',externalId:'a'}]});
  const month=r=>({rosterId:r.versionId,start:'2026-11-02',end:'2026-11-02',attendanceDrivesMeal:true,attendanceRuleRef:'confirmed-rule',calendar:[{rowKey:'a',date:'2026-11-02',eligible:true,ref:'calendar/a'}],observations:[{studentId:r.entries[0].studentId,class:'7 A',date:'2026-11-02',raw:null,complete:true,blankIsPresent:true,nIsAbsence:true,ref:'attendance/a'}],control:{scope:{roster:r.versionId,start:'2026-11-02',end:'2026-11-02',category:'benefit',mealType:'lunch',unit:'meal-per-student-date'},value:1,ref:'cafeteria'}});
  t.after(()=>{db.close();rmSync(dir,{recursive:true,force:true});});
  return {db,file,store,register,commit,roster,month};
}

test('malformed cafeteria scope is rejected before staging or consuming approval',t=>{
  const f=fixture(t),r=f.commit(f.register('roster',f.roster())),m=f.month(r),op=f.store();
  const counts=()=>['imports','approvals','journals','receipts'].map(table=>f.db.prepare('SELECT count(*) n FROM '+table).get().n);
  const before=counts();
  const invalid=[undefined,null,[],{}, {...m.control.scope,roster:''},{...m.control.scope,start:'2026-02-30'},{...m.control.scope,start:'2026-11-03'},{...m.control.scope,mealType:''},{...m.control.scope,unit:'students'}];
  for(const scope of invalid){
    const bad=structuredClone(m);bad.control.scope=scope;
    assert.throws(()=>op.prepare(f.register('month',bad)),/INVALID_CONTROL/);
    assert.deepEqual(counts(),before);
  }
});

test('cafeteria control accepts a valid different scope and rejects invalid evidence revisions',t=>{
  const f=fixture(t),r=f.commit(f.register('roster',f.roster())),m=f.month(r);
  m.control.scope.category='different-benefit';
  const j=f.commit(f.register('month',m));
  assert.equal(j.status,'different-scope');assert.equal(j.report.comparison.difference,null);
  const count=f.db.prepare('SELECT count(*) n FROM sources').get().n;
  assert.throws(()=>f.store().registerMealEvidence({baseJournalId:j.versionId,sourceRef:'new-control',actors:['operator','reviewer'],updates:{control:{value:1,ref:'missing-scope'}}}),/INVALID_CONTROL/);
  assert.equal(f.db.prepare('SELECT count(*) n FROM sources').get().n,count);
  assert.deepEqual(f.store().readJournal(j.versionId),j);
});

test('confirmed historical names require identity review after restart and explicit decisions reuse the student',t=>{
  const f=fixture(t),original=f.commit(f.register('roster',f.roster())),p=f.roster();
  p.rows[0].name='Synthetic Ё Alias';
  const renamed=f.commit(f.register('roster',p));
  p.rows[0].name='Synthetic Latest';f.commit(f.register('roster',p));
  assert.equal(renamed.entries[0].studentId,original.entries[0].studentId);
  const noId=f.roster();noId.rows[0].name='  synthetic е   alias  ';delete noId.rows[0].namespace;delete noId.rows[0].externalId;
  const source=f.register('roster',noId),reopened=openDatabase(f.file);
  try{
    const partial=f.commit(source,'school',reopened);
    assert.equal(partial.entries[0].issue,'IDENTITY_REVIEW_REQUIRED');assert.equal(partial.entries[0].studentId,null);
    assert.equal(reopened.prepare("SELECT count(*) n FROM students WHERE school_id='school'").get().n,1);
    const resolved=structuredClone(noId);resolved.identityDecisions=[{rowKey:'a',studentId:original.entries[0].studentId,ref:'confirmed-name-history'}];
    const same=f.commit(f.register('roster',resolved),'school',reopened);
    assert.equal(same.status,'approved');assert.equal(same.entries[0].studentId,original.entries[0].studentId);
    assert.deepEqual(f.store('operator','school',reopened).readRoster(original.versionId),original);
    assert.deepEqual(f.store('operator','school',reopened).readRoster(renamed.versionId),renamed);
  }finally{reopened.close();}
});

test('confirmed aliases preserve distinct IDs in a common namespace and require review for a new namespace',t=>{
  const f=fixture(t),first=f.commit(f.register('roster',f.roster())),renamed=f.roster();
  renamed.rows[0].name='Synthetic Alias';f.commit(f.register('roster',renamed));
  const unknown=structuredClone(renamed);unknown.rows[0].namespace='unmapped-namespace';
  const partial=f.commit(f.register('roster',unknown));
  assert.equal(partial.entries[0].issue,'IDENTITY_REVIEW_REQUIRED');
  const twins=structuredClone(renamed);twins.inventory.push('b');twins.rows.push({...twins.rows[0],rowKey:'b',externalId:'b'});
  const both=f.commit(f.register('roster',twins));
  assert.equal(both.status,'approved');assert.equal(both.entries[0].studentId,first.entries[0].studentId);
  assert.notEqual(both.entries[0].studentId,both.entries[1].studentId);
});

test('confirmed aliases remain school-scoped and unresolved rows do not create aliases',t=>{
  const f=fixture(t);f.commit(f.register('roster',f.roster()));
  const renamed=f.roster();renamed.rows[0].name='Synthetic Alias';f.commit(f.register('roster',renamed));
  const isolated=structuredClone(renamed);delete isolated.rows[0].namespace;delete isolated.rows[0].externalId;
  const other=f.commit(f.register('roster',isolated,'other'),'other');assert.equal(other.status,'approved');
  const uncertain=f.roster();uncertain.rows[0].name='Unconfirmed Alias';delete uncertain.rows[0].namespace;delete uncertain.rows[0].externalId;
  uncertain.inventory.push('b');uncertain.rows.push({...uncertain.rows[0],rowKey:'b'});
  const partial=f.commit(f.register('roster',uncertain));assert.equal(partial.unresolved,2);
  uncertain.rows.pop();uncertain.inventory.pop();
  const fresh=f.commit(f.register('roster',uncertain));assert.equal(fresh.status,'approved');assert.ok(fresh.entries[0].studentId);
});
