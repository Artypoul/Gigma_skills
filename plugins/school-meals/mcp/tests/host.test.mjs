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
