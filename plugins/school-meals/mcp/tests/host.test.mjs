import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, writeFileSync, mkdirSync, symlinkSync, chmodSync, realpathSync } from 'node:fs';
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
  assert.equal(receipt.status,'verified');assert.equal(receipt.schemaVersion,7);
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

test('XLSX role and canonical path bindings survive separate host configurations and restart',t=>{
  const dir=mkdtempSync(join(tmpdir(),'school-paths-')),database=join(dir,'school.sqlite');
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  const source=join(dir,'donor.xlsx'),copy=join(dir,'copy.xlsx'),other=join(dir,'other.xlsx');
  for(const path of [source,copy,other])writeFileSync(path,'synthetic placeholder');
  const config={syntheticOnly:true,database,school:'school',actor:'operator'};
  const xlsx={pythonExecutable:realpathSync(process.env.SCHOOL_MEALS_TEST_PYTHON),sources:[{id:'donor',path:source}],copies:[{id:'copy',path:copy}]};
  const host=createSyntheticHost({...config,xlsx});host.db.close();
  assert.throws(()=>createSyntheticHost({...config,xlsx:{...xlsx,sources:[],copies:[{id:'new-alias',path:source}]}}),/XLSX_BINDING_CONFLICT/);
  assert.throws(()=>createSyntheticHost({...config,xlsx:{...xlsx,copies:[{id:'copy',path:other}]}}),/XLSX_BINDING_CONFLICT/);
  assert.throws(()=>createSyntheticHost({...config,xlsx:{...xlsx,copies:[{id:'copy',path:copy},{id:'alias',path:copy}]}}),/XLSX_BINDING_CONFLICT/);
  assert.throws(()=>createSyntheticHost({...config,xlsx:{...xlsx,sources:[{id:'alias',path:copy}],copies:[]}}),/XLSX_BINDING_CONFLICT/);
  const reopened=createSyntheticHost({...config,xlsx});reopened.db.close();
});
test('private database rejects dangling symbolic links and unsafe sidecar paths', {skip:process.platform==='win32'},t=>{
  const dir=mkdtempSync(join(tmpdir(),'school-unsafe-')),database=join(dir,'school.sqlite');
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  const config={syntheticOnly:true,database,school:'school',actor:'operator'};
  symlinkSync(join(dir,'not-created.sqlite'),database);
  assert.throws(()=>createSyntheticHost(config),/INVALID_DATABASE_PATH/);
  rmSync(database);
  symlinkSync(join(dir,'not-created-wal'),database+'-wal');
  assert.throws(()=>createSyntheticHost(config),/INVALID_DATABASE_PATH/);
  rmSync(database+'-wal');
  const host=createSyntheticHost(config);host.db.close();
  chmodSync(database,0o644);
  assert.throws(()=>createSyntheticHost(config),/PRIVATE_DATABASE_REQUIRED/);
});

test('v4 legacy donor binding requires original configuration before copy operations',async t=>{
  const dir=mkdtempSync(join(tmpdir(),'school-migration-')),database=join(dir,'school.sqlite');
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  const source=join(dir,'source.xlsx'),copy=join(dir,'copy.xlsx');
  for(const path of [source,copy])writeFileSync(path,'synthetic placeholder');
  const config={syntheticOnly:true,database,school:'school',actor:'reviewer'};
  const host=createSyntheticHost(config);
  await executeAdmin(host,'init',{actors:[{actor:'reviewer',role:'approver'}],year:'year',start:'2026-09-01',end:'2027-06-30'});
  host.db.prepare("INSERT INTO forbidden_targets VALUES(?, 'xlsx', ?)").run('school','source');
  host.db.exec('DROP TRIGGER source_registration_order_insert; DROP TABLE source_registration_order; DROP TABLE folder_selections; DROP TABLE folder_scans; DROP TABLE xlsx_file_bindings; PRAGMA user_version=4;');
  host.db.close();
  const xlsx={pythonExecutable:realpathSync(process.env.SCHOOL_MEALS_TEST_PYTHON),sources:[],copies:[{id:'copy',path:copy}]};
  assert.throws(()=>createSyntheticHost({...config,xlsx}),/LEGACY_XLSX_BINDING_REQUIRED/);
  const reopened=createSyntheticHost({...config,xlsx:{...xlsx,sources:[{id:'source',path:source}]}});
  try{
    assert.equal(reopened.db.prepare('PRAGMA user_version').get().user_version,7);
    assert.equal(reopened.db.prepare('SELECT count(*) n FROM xlsx_file_bindings').get().n,2);
    assert.equal(reopened.db.prepare('SELECT id FROM schools').get().id,'school');
    assert.throws(()=>reopened.db.exec('DELETE FROM xlsx_file_bindings'),/IMMUTABLE_HISTORY/);
  }finally{reopened.db.close();}
});

test('schema 5 to 6 is additive; prior bindings and school records survive',async t=>{
  const dir=mkdtempSync(join(tmpdir(),'school-v5-')),database=join(dir,'school.sqlite');
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  const config={syntheticOnly:true,database,school:'s',actor:'a'};
  let host=createSyntheticHost(config);
  await executeAdmin(host,'init',{actors:[{actor:'a',role:'operator'}],year:'year',start:'2026-09-01',end:'2027-06-30'});
  host.db.prepare("INSERT INTO xlsx_file_bindings VALUES(?,?,'source')").run('old','a'.repeat(64));
  host.db.exec('DROP TRIGGER source_registration_order_insert; DROP TABLE source_registration_order; DROP TABLE folder_selections; DROP TABLE folder_scans; PRAGMA user_version=5;');host.db.close();
  host=createSyntheticHost(config);
  try{
    assert.equal(host.db.prepare('PRAGMA user_version').get().user_version,7);
    assert.equal(host.db.prepare('SELECT file_id FROM xlsx_file_bindings').get().file_id,'old');
    assert.equal(host.db.prepare('SELECT id FROM schools').get().id,'s');
    assert.equal(host.db.prepare('SELECT count(*) n FROM folder_scans').get().n,0);
  }finally{host.db.close();}
});
