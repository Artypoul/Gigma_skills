// Trusted LOCAL host administration, never an MCP tool. Run only on a
// synthetic database, with a principal/config supplied by the administrator.
import { readHostConfig, createSyntheticHost } from './host.mjs';
import { provisionSchool, registerAcademicYear, registerSyntheticSource } from './store.mjs';
import { rosterFromWorkbook, attendanceFromWorkbook } from './integrations/workbook.mjs';
import { registerSyntheticCopy, forbidExportTarget } from './exports/service.mjs';
import { backupDatabase } from './db/backup.mjs';
import { resolve } from 'node:path';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
const check=(x,code)=>{if(!x)throw Error(code);};
export async function executeAdmin(host,command,input){
  const {db,principal,store,reader,copyProvider,exports,config}=host;
  const school=principal.school;
  const requireRole=role=>check(db.prepare('SELECT 1 FROM roles WHERE school_id=? AND actor_id=? AND role=?').get(school,principal.actor,role),'ACCESS_DENIED');
  if(command==='init'){
    provisionSchool(db,{...input,school});return {status:'initialized'};
  }
  if(command==='register-academic-year'){
    requireRole('approver');return registerAcademicYear(db,{school,year:input.year,start:input.start,end:input.end});
  }
  if(command==='register-roster-list'){
    requireRole('operator');
    const valid=x=>typeof x==='string'&&x.trim().length>0&&x.length<=512;
    check(input&&valid(input.sourceKey)&&input.sourceKey.length<=480&&valid(input.sourceRef)&&input.scope&&['year','category','mealType','start','end'].every(k=>valid(input.scope[k])),'INVALID_ROSTER_LIST');
    check(Array.isArray(input.students)&&input.students.length>0&&input.students.length<=10000,'INVALID_ROSTER_LIST');
    const rows=input.students.map((s,i)=>{
      check(s&&valid(s.name)&&valid(s.class)&&(s.rowKey===undefined||valid(s.rowKey))&&
        ((s.externalId===undefined&&s.namespace===undefined)||(valid(s.externalId)&&valid(s.namespace))),'INVALID_ROSTER_LIST');
      return {rowKey:s.rowKey??'row-'+(i+1),kind:'student',name:s.name,class:s.class,...(s.externalId!==undefined?{namespace:s.namespace,externalId:s.externalId}:{})};
    });
    const inventory=rows.map(r=>r.rowKey);check(new Set(inventory).size===inventory.length,'INVALID_ROSTER_LIST');
    const {year,category,mealType,start,end}=input.scope;
    const payload={year,category,mealType,start,end,inventory,rows,sourceRef:input.sourceRef,identityDecisions:input.identityDecisions??[],membershipDecisions:input.membershipDecisions??[]};
    const version=createHash('sha256').update(JSON.stringify(payload)).digest('hex');
    const sourceVersionId=registerSyntheticSource(db,{school,sourceKey:'manual-roster:'+input.sourceKey,version,kind:'roster',payload,actors:input.actors});
    return {sourceVersionId,kind:'roster',rows:rows.length};
  }
  if(command==='register-roster'||command==='register-month'){
    requireRole('operator');check(reader,'XLSX_PROVIDER_NOT_CONFIGURED');
    check(typeof input.mappingVersion==='string'&&/^[A-Za-z0-9_-]{1,80}$/.test(input.mappingVersion),'INVALID_MAPPING_VERSION');
    const workbook=reader.read(input.fileId);
    const kind=command==='register-roster'?'roster':'month';
    const payload=kind==='roster'?rosterFromWorkbook(workbook,input.mapping,input.scope):attendanceFromWorkbook(workbook,input.mapping,store.readRosterForImport(input.scope.rosterId),input.scope);
    // A quarter/semester workbook can legitimately be imported for several
    // different periods without pretending that its physical revision changed.
    const scopeKey=kind==='roster'?[kind,payload.year,payload.category,payload.mealType,payload.start,payload.end]:[kind,payload.rosterId,payload.start,payload.end];
    const scopedVersion=createHash('sha256').update(JSON.stringify([workbook.version,input.mappingVersion,scopeKey,...(input.scope.folderRosterSelection?[input.scope.folderRosterSelection]:[])])).digest('hex');
    const sourceVersionId=registerSyntheticSource(db,{school,sourceKey:input.fileId,version:scopedVersion,kind,payload,actors:input.actors});
    // Source ID deny-list persists even if subsequent host configuration changes.
    forbidExportTarget(db,{school,provider:'xlsx',fileId:input.fileId});
    return {sourceVersionId,kind};
  }
  if(command==='review-folder-scan'){
    requireRole('operator');check(host.folders,'FOLDER_PROVIDER_NOT_CONFIGURED');return host.folders.reviewScan(input.scanId);
  }
  if(command==='register-folder-roster'){
    requireRole('operator');check(host.folders,'FOLDER_PROVIDER_NOT_CONFIGURED');const draft=host.folders.prepareRosterRegistration(input);
    const {reader,...args}=draft;return executeAdmin({...host,reader},'register-roster',args);
  }
  if(command==='review-folder-selection'){
    requireRole('operator');check(host.folders,'FOLDER_PROVIDER_NOT_CONFIGURED');return host.folders.review(input.selectionId);
  }
  if(command==='register-folder-selection'){
    requireRole('operator');check(host.folders,'FOLDER_PROVIDER_NOT_CONFIGURED');
    const batch=host.folders.prepareRegistration(input);
    return executeAdmin({...host,reader:batch.reader},'register-month-batch',{files:batch.files,scope:batch.scope,actors:batch.actors});
  }
  if(command==='register-month-batch'){
    requireRole('operator');check(reader,'XLSX_PROVIDER_NOT_CONFIGURED');
    check(Array.isArray(input.files)&&input.files.length>0&&input.files.length<=128&&input.files.every(f=>f&&typeof f.fileId==='string'&&f.fileId.length>0&&typeof f.mappingVersion==='string'&&/^[A-Za-z0-9_-]{1,80}$/.test(f.mappingVersion))&&new Set(input.files.map(f=>f.fileId)).size===input.files.length,'INVALID_BATCH_FILES');
    const roster=store.readRosterForImport(input.scope.rosterId);
    // Canonical batch ordering makes the same logical capture idempotent.
    const files=[...input.files].sort((a,b)=>a.fileId<b.fileId?-1:a.fileId>b.fileId?1:0);
    let captureBytes=0,observationCount=0;
    const captures=files.map(f=>{
      const workbook=reader.read(f.fileId),capture=attendanceFromWorkbook(workbook,f.mapping,roster,input.scope);
      observationCount+=capture.observations.length;
      captureBytes+=Buffer.byteLength(JSON.stringify(capture));
      check(observationCount<=100000,'GRID_TOO_LARGE');
      check(captureBytes<=8*1024*1024,'SOURCE_TOO_LARGE');
      return capture;
    });
    const combined={...input.scope,
      observations:captures.flatMap(c=>c.observations.map(o=>({...o,ref:JSON.stringify([c.workbook.fileId,o.ref])}))),
      workbooks:captures.map(c=>c.workbook),
      physicalInventory:captures.map(c=>({fileId:c.workbook.fileId,rows:c.physicalInventory})),
      unmatchedSourceRows:captures.flatMap(c=>c.unmatchedSourceRows.map(r=>({...r,fileId:c.workbook.fileId})))
    };
    const digest=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
    const sourceKey='month-batch:'+digest(files.map(f=>f.fileId));
    const version=digest([input.scope.rosterId,input.scope.start,input.scope.end,files.map((f,i)=>[f.fileId,f.mappingVersion,captures[i].workbook.version]),...(input.scope.folderSelection?[digest(input.scope)]:[])]);
    // Fail closed on every donor identity, even after host reconfiguration.
    for(const f of files)forbidExportTarget(db,{school,provider:'xlsx',fileId:f.fileId});
    const sourceVersionId=registerSyntheticSource(db,{school,sourceKey,version,kind:'month',payload:combined,actors:input.actors});
    return {sourceVersionId,kind:'month',files:files.length};
  }
  if(command==='register-meal-evidence')return store.registerMealEvidence(input);
  if(command==='preview-import')return store.preview(input.importId);
  if(command==='approve-import')return store.approve(input.importId,input.planHash);
  if(command==='register-copy'){
    requireRole('approver');check(copyProvider&&exports,'XLSX_COPY_PROVIDER_NOT_CONFIGURED');
    copyProvider.read(input.fileId);
    const targetId=registerSyntheticCopy(db,{school,provider:'xlsx',fileId:input.fileId,template:input.template,actors:input.actors,copyOnly:true});
    return {targetId};
  }
  if(command==='approve-export'){check(exports,'EXPORT_PROVIDER_NOT_CONFIGURED');return exports.approve(input.planId,input.planHash);}
  if(command==='recover-export'){check(exports,'EXPORT_PROVIDER_NOT_CONFIGURED');return exports.recover(input.operationId,{settled:input.settled,receipt:input.receipt});}
  if(command==='backup'){requireRole('approver');check(typeof config.backupDirectory==='string','BACKUP_DIRECTORY_REQUIRED');return backupDatabase(db,config.backupDirectory,input.name);}
  throw Error('UNKNOWN_ADMIN_COMMAND');
}
async function main(){
  const cfg=process.env.SCHOOL_MEALS_HOST_CONFIG;check(typeof cfg==='string','HOST_CONFIG_REQUIRED');
  const host=createSyntheticHost(readHostConfig(cfg));
  try{
    const chunks=[];let size=0;
    for await(const chunk of process.stdin){size+=chunk.length;check(size<=2*1024*1024,'ADMIN_INPUT_TOO_LARGE');chunks.push(chunk);}
    const input=JSON.parse(Buffer.concat(chunks).toString('utf8')||'{}');
    process.stdout.write(JSON.stringify(await executeAdmin(host,process.argv[2],input))+'\n');
  }finally{host.db.close();}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url))main().catch(e=>{
  // Stable code only: no user file paths, names, credentials or stack traces.
  const code=/^[A-Z_]{1,80}$/.test(e?.message??'')?e.message:'ADMIN_OPERATION_FAILED';
  process.stderr.write(code+'\n');process.exitCode=1;
});
