import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, writeFileSync, mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createSyntheticHost, readHostConfig } from '../src/host.mjs';
import { executeAdmin } from '../src/admin.mjs';
import { openDatabase } from '../src/db/sqlite.mjs';
test('local synthetic host config, admin init, SQLite consistent backup and restore read',async t=>{
  const dir=mkdtempSync(join(tmpdir(),'school-host-')),backupDirectory=join(dir,'backups');mkdirSync(backupDirectory,{mode:0o700});
  const config={syntheticOnly:true,database:join(dir,'school.sqlite'),school:'synthetic',actor:'reviewer',backupDirectory};
  const cfg=join(dir,'host.json');writeFileSync(cfg,JSON.stringify(config),{mode:0o600});
  const host=createSyntheticHost(readHostConfig(cfg));t.after(()=>{host.db.close();rmSync(dir,{recursive:true,force:true});});
  await executeAdmin(host,'init',{actors:[{actor:'reviewer',role:'approver'}],year:'year',start:'2026-09-01',end:'2027-06-30'});
  const receipt=await executeAdmin(host,'backup',{name:'snapshot.sqlite'});
  assert.equal(receipt.status,'verified');assert.equal(receipt.schemaVersion,4);
  const reopened=openDatabase(join(backupDirectory,'snapshot.sqlite'));
  try{assert.equal(reopened.prepare('SELECT id FROM schools').get().id,'synthetic');assert.equal(reopened.prepare('SELECT role FROM roles').get().role,'approver');}finally{reopened.close();}
  await assert.rejects(executeAdmin(host,'backup',{name:'snapshot.sqlite'}));
  await assert.rejects(executeAdmin(host,'backup',{name:'../school.sqlite'}),/INVALID_BACKUP_NAME/);
  assert.throws(()=>createSyntheticHost({...config,syntheticOnly:false}),/SYNTHETIC_HOST_REQUIRED/);
});

test('trusted manual list: register, discover, approve, persist and replay without XLSX',async t=>{
  const dir=mkdtempSync(join(tmpdir(),'school-list-')),config={syntheticOnly:true,database:join(dir,'school.sqlite'),school:'school'};
  const approver=createSyntheticHost({...config,actor:'reviewer'}),operator=createSyntheticHost({...config,actor:'operator'});
  t.after(()=>{operator.db.close();approver.db.close();rmSync(dir,{recursive:true,force:true});});
  await executeAdmin(approver,'init',{actors:[{actor:'reviewer',role:'approver'},{actor:'operator',role:'operator'}],year:'year',start:'2026-09-01',end:'2027-06-30'});
  const input={sourceKey:'benefit-list',sourceRef:'trusted synthetic list',scope:{year:'year',category:'benefit',mealType:'lunch',start:'2026-11-01',end:'2026-11-30'},actors:['operator','reviewer'],students:[{name:'Synthetic One',class:'7 A',namespace:'test',externalId:'1'},{name:'Synthetic Two',class:'7 B',namespace:'test',externalId:'2'}]};
  await assert.rejects(executeAdmin(approver,'register-roster-list',input),/ACCESS_DENIED/);
  const capture=await executeAdmin(operator,'register-roster-list',input);
  assert.deepEqual(await executeAdmin(operator,'register-roster-list',input),capture);
  assert.equal(operator.store.listSources('roster').rows[0].sourceVersionId,capture.sourceVersionId);
  const p=operator.store.prepare(capture.sourceVersionId,'roster');
  const a=await executeAdmin(approver,'approve-import',{importId:p.importId,planHash:p.planHash});
  const result=operator.store.commit({...p,...a,idempotencyKey:'list-test'});
  assert.equal(result.status,'approved');assert.equal(result.rows,2);
  assert.equal(operator.store.rosterPage(result.versionId).entries[0].name,undefined);
  assert.equal(operator.store.listSources('roster').rows[0].status,'committed');
  await assert.rejects(executeAdmin(operator,'register-meal-evidence',{baseJournalId:'missing',sourceRef:'trusted',updates:{control:null},actors:input.actors}),/ACCESS_DENIED/);
  await assert.rejects(executeAdmin(operator,'register-roster-list',{...input,students:[{name:'Synthetic',class:'7 A',externalId:'1'}]}),/INVALID_ROSTER_LIST/);
});
