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
  if(command==='register-roster'||command==='register-month'){
    requireRole('operator');check(reader,'XLSX_PROVIDER_NOT_CONFIGURED');
    check(typeof input.mappingVersion==='string'&&/^[A-Za-z0-9_-]{1,80}$/.test(input.mappingVersion),'INVALID_MAPPING_VERSION');
    const workbook=reader.read(input.fileId);
    const kind=command==='register-roster'?'roster':'month';
    const payload=kind==='roster'?rosterFromWorkbook(workbook,input.mapping,input.scope):attendanceFromWorkbook(workbook,input.mapping,store.readRosterForImport(input.scope.rosterId),input.scope);
    // A quarter/semester workbook can legitimately be imported for several
    // different periods without pretending that its physical revision changed.
    const scopeKey=kind==='roster'?[kind,payload.year,payload.category,payload.mealType,payload.start,payload.end]:[kind,payload.rosterId,payload.start,payload.end];
    const scopedVersion=createHash('sha256').update(JSON.stringify([workbook.version,input.mappingVersion,scopeKey])).digest('hex');
    const sourceVersionId=registerSyntheticSource(db,{school,sourceKey:input.fileId,version:scopedVersion,kind,payload,actors:input.actors});
    // Source ID deny-list persists even if subsequent host configuration changes.
    forbidExportTarget(db,{school,provider:'xlsx',fileId:input.fileId});
    return {sourceVersionId,kind};
  }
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
